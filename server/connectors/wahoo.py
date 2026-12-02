"""Wahoo Cloud API (OAuth 2.0). Hämtar pass från Wahoo-cykeldatorer och trainers."""
import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .. import analysis, db
from .fileimport import _iso

BASE = "https://api.wahooligan.com"
SCOPES = "user_read workouts_read offline_data"
# Wahoos passtyper enligt min tolkning av deras lista (inte verifierad mot riktiga svar):
# löpning 1, 3, 4, 5. Cykling 0, 11-17 och inomhus 61-64. Övriga räknas som övrigt.
RUN_TYPES = {1, 3, 4, 5}
RIDE_TYPES = {0, 11, 12, 13, 14, 15, 16, 17, 49, 61, 62, 63, 64}

INFO = {
    "id": "wahoo", "name": "Wahoo",
    "what": "Cykelpass från Wahoo ELEMNT, KICKR och Wahoo-appen.",
    "fields": [{"key": "client_id", "label": "Client ID", "secret": False},
               {"key": "client_secret", "label": "Client Secret", "secret": True}],
    "guide": [
        "Gå till developers.wahooligan.com och logga in med ditt Wahoo-konto.",
        "Skapa en ny app (Sandbox räcker för eget bruk). Namn och beskrivning spelar ingen roll.",
        "Ange Redirect URI: {redirect}",
        "Kryssa i behörigheterna user_read, workouts_read och offline_data.",
        "Kopiera Client ID och Client Secret hit och välj Spara.",
        "Välj sedan Anslut Wahoo och godkänn i fönstret som öppnas.",
    ],
    "link": "https://developers.wahooligan.com",
    "oauth": True,
    "note": "Om Wahoo kräver https i Redirect URI fungerar inte den lokala adressen. Använd då filimport tills appen körs i molnet.",
}


class ApiError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def _http(url, data=None, headers=None, timeout=30, raw=False):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers=dict(headers or {}, Accept="*/*" if raw else "application/json"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
            return b if raw else json.loads(b.decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise ApiError("Wahoo svarade med fel %d: %s" % (e.code, e.read().decode("utf-8", "ignore")[:200]), e.code)
    except urllib.error.URLError as e:
        raise ApiError("Kunde inte nå Wahoo: %s" % e.reason)


def authorize_url(uid, redirect):
    c = db.get(uid, "conn_wahoo") or {}
    if not c.get("client_id"):
        raise ApiError("Spara Client ID och Client Secret först.")
    return BASE + "/oauth/authorize?" + urllib.parse.urlencode(
        {"client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPES})


def _store(uid, d):
    db.put(uid, "wahoo_token", {"access": d["access_token"], "refresh": d.get("refresh_token"),
                                "exp": time.time() + float(d.get("expires_in") or 7200) - 120})


def exchange(uid, code, redirect):
    c = db.get(uid, "conn_wahoo") or {}
    _store(uid, _http(BASE + "/oauth/token", {"client_id": c["client_id"], "client_secret": c["client_secret"], "code": code,
                                              "grant_type": "authorization_code", "redirect_uri": redirect}))


def _token(uid):
    t = db.get(uid, "wahoo_token")
    if not t:
        raise ApiError("Wahoo är inte anslutet ännu. Välj Anslut Wahoo.")
    if t["exp"] > time.time():
        return t["access"]
    c = db.get(uid, "conn_wahoo") or {}
    _store(uid, _http(BASE + "/oauth/token", {"client_id": c["client_id"], "client_secret": c["client_secret"],
                                              "grant_type": "refresh_token", "refresh_token": t["refresh"]}))
    return db.get(uid, "wahoo_token")["access"]


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _detail(uid, wid):
    return _http(BASE + "/v1/workouts/%s" % wid, headers={"Authorization": "Bearer " + _token(uid)})


def _fit_url(summary):
    f = (summary or {}).get("file") or {}
    return f.get("url") if isinstance(f, dict) else None


def download_fit(uid, activity):
    """FIT-filen för ett pass. Länken sparas vid synk, annars hämtas den från passets detaljer."""
    try:
        raw = json.loads(activity.get("raw") or "{}")
    except ValueError:
        raw = {}
    url = raw.get("fit_url")
    if not url:
        url = _fit_url((_detail(uid, activity["source_id"]) or {}).get("workout_summary"))
    if not url:
        return None
    try:
        return _http(url, raw=True, timeout=60)        # länken går till Wahoos fillagring och kräver ingen token
    except ApiError as e:
        if e.code in (403, 404, 410):                  # gammal länk: hämta en ny en gång
            url = _fit_url((_detail(uid, activity["source_id"]) or {}).get("workout_summary"))
            return _http(url, raw=True, timeout=60) if url else None
        raise


def sync(uid, days=None):
    first = not db.get(uid, "wahoo_synced")
    since = time.time() - (days or (120 if first else 14)) * 86400
    res = {"new": 0, "seen": 0, "warnings": []}
    limited = False
    page = 1
    while page <= 20:
        d = _http(BASE + "/v1/workouts?page=%d&per_page=50" % page, headers={"Authorization": "Bearer " + _token(uid)})
        ws = d.get("workouts") or []
        stop = False
        for w in ws:
            try:
                ts = _iso(str(w.get("starts")))
            except Exception:
                continue
            if ts < since:
                stop = True
                continue
            res["seen"] += 1
            if db.one("SELECT 1 FROM activities WHERE user_id=? AND source='wahoo' AND source_id=?", (uid, str(w.get("id")))):
                continue
            s = w.get("workout_summary") or {}
            if not s:                       # listan saknar sammanfattningen: hämta passets detaljer
                try:
                    s = (_detail(uid, w.get("id")) or {}).get("workout_summary") or {}
                except ApiError as e:
                    res["warnings"].append("Detaljer för ett pass kunde inte hämtas: %s" % e)
                    if e.code == 429:       # resten hämtas nästa synk
                        limited = stop = True
                        break
            tid = w.get("workout_type_id")
            sport = "run" if tid in RUN_TYPES else "ride" if tid in RIDE_TYPES else "other"
            dur = _f(s.get("duration_active_accum")) or (_f(w.get("minutes")) or 0) * 60
            if analysis.add_activity(uid, "wahoo", w.get("id"), sport, w.get("name"), ts, dur, _f(s.get("distance_accum")),
                                     _f(s.get("heart_rate_avg")), None, _f(s.get("ascent_accum")), _f(s.get("power_avg")),
                                     {"workout_type_id": tid, "fit_url": _fit_url(s),
                                      "summary": {k: v for k, v in s.items() if not isinstance(v, (dict, list))}}):
                res["new"] += 1
        if stop or len(ws) < 50:
            break
        page += 1
    if limited:
        res["warnings"].append("Wahoo begränsar antalet anrop. Resten av passen hämtas vid nästa synk.")
    else:                                   # vid begränsning räknas synken inte som klar, så hela perioden gås igenom igen
        db.put(uid, "wahoo_synced", time.time())
    return res
