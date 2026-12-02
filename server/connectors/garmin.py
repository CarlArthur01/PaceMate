"""Garmin Connect Personal API (lanserat oktober 2026). Bara läsning av egen data.

Nyckeln byts mot en åtkomsttoken som gäller 24 timmar. Sökvägarna kommer från Garmins officiella
Python-klient (github.com/garmin/connect-personal-api-python). Svarens exakta fält är inte
dokumenterade i klartext, så tolkningen nedan letar efter flera tänkbara fältnamn och sparar rådata.
"""
import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from .. import analysis, db

BASE = "https://personal.connectapi.garmin.com"
TOKEN_URL = BASE + "/personalapitoken-service/personal-api/personal-api-key/token"

INFO = {
    "id": "garmin", "name": "Garmin",
    "what": "Pass, sömn, HRV och vilopuls från din Garmin-klocka.",
    "fields": [{"key": "api_key", "label": "Personlig API-nyckel", "secret": True}],
    "guide": [
        "Logga in på connect.garmin.com i en webbläsare (inte i mobilappen).",
        "Öppna Inställningar och välj Personal API Key längst ned i listan.",
        "Välj Create Key, godkänn villkoren och välj hur länge nyckeln ska gälla.",
        "Kopiera nyckeln direkt. Garmin visar den bara en gång.",
        "Klistra in nyckeln här och välj Spara och synka.",
    ],
    "link": "https://connect.garmin.com/app/settings/personalApiToken",
    "note": "Nyckeln sparas bara i databasen på den här datorn. När den går ut skapar du en ny på samma ställe.",
}


class ApiError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def _http(url, headers, method="GET", timeout=30, raw=False):
    """Returnerar tolkad JSON, eller råtext om svaret inte är JSON. raw=True ger bytes (filer)."""
    h = {"Accept": "*/*" if raw else "application/json, text/plain, */*", "User-Agent": "Pacemate/1.0"}
    h.update(headers)
    req = urllib.request.Request(url, headers=h, method=method, data=b"" if method == "POST" else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if raw:
                return r.read()
            body = r.read().decode("utf-8", "replace").strip()
            if not body:
                return None
            try:
                return json.loads(body)
            except ValueError:
                return body
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace").strip()[:200]
        if e.code in (401, 403):
            raise ApiError("Garmin godkände inte nyckeln (%d). Kontrollera att den är rätt kopierad och inte har gått ut. %s" % (e.code, detail), e.code)
        if e.code == 429:
            raise ApiError("Garmin begränsar antalet anrop just nu. Försök igen om en stund.", 429)
        raise ApiError("Garmin svarade med fel %d för %s. %s" % (e.code, url.split("?")[0].replace(BASE, ""), detail), e.code)
    except urllib.error.URLError as e:
        raise ApiError("Kunde inte nå Garmin: %s" % e.reason)


def _token(uid):
    tok = db.get(uid, "garmin_token")
    if tok and tok.get("exp", 0) > time.time() + 300:
        return tok["t"]
    cred = db.get(uid, "conn_garmin") or {}
    if not cred.get("api_key"):
        raise ApiError("Ingen Garmin-nyckel är sparad.")
    d = _http(TOKEN_URL, {"Authorization": "ApiKey " + cred["api_key"].strip()}, "POST")
    if isinstance(d, str):                      # token som ren text
        t, d = d.strip().strip('"'), {}
    else:
        d = d or {}
        t = d.get("access_token") or d.get("accessToken") or d.get("token") or find(d, ["access_token", "accessToken", "token"])
    if not t:
        raise ApiError("Garmin gav ingen åtkomsttoken. Svar: %s" % json.dumps(d)[:200])
    db.put(uid, "garmin_token", {"t": t, "exp": time.time() + min(float(d.get("expires_in") or 82800), 82800)})
    return t


def _get(uid, path, params=None, raw=False):
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    return _http(url, {"Authorization": "Bearer " + _token(uid)}, raw=raw, timeout=60 if raw else 30)


def download_fit(uid, activity):
    """Originalfilen för ett pass (en ZIP med FIT-filen). None om Garmin inte har någon fil."""
    try:
        return _get(uid, "/download-service/files/activity/%s" % activity["source_id"], raw=True)
    except ApiError as e:
        if e.code in (404, 410):
            return None
        raise


def find(obj, names, depth=0):
    """Letar rekursivt efter första nyckel som matchar något av namnen."""
    if depth > 5:
        return None
    if isinstance(obj, dict):
        for n in names:
            if obj.get(n) is not None and not isinstance(obj[n], (dict, list)):
                return obj[n]
        for v in obj.values():
            r = find(v, names, depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj[:3]:
            r = find(v, names, depth + 1)
            if r is not None:
                return r
    return None


def _rows(d):
    if isinstance(d, list):
        return d
    if isinstance(d, dict):
        for v in d.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return v
    return []


def _parse_time(a):
    g = a.get("startTimeGMT") or a.get("startTimeGmt")
    loc = a.get("startTimeLocal")

    def p(s):
        return dt.datetime.fromisoformat(str(s).replace("T", " ").replace("Z", "").split(".")[0])
    if isinstance(a.get("beginTimestamp"), (int, float)):
        ts = a["beginTimestamp"] / 1000.0
        return ts, (p(loc) if loc else dt.datetime.fromtimestamp(ts))
    if g:
        ts = p(g).replace(tzinfo=dt.timezone.utc).timestamp()
        return ts, (p(loc) if loc else dt.datetime.fromtimestamp(ts))
    if loc:
        l = p(loc)
        return l.timestamp(), l
    return None, None


def pick_duration(a):
    """Löpning och cykling: tid i rörelse. Styrka och annat utan sträcka: hela passets tid, annars räknas bara själva lyften."""
    if a.get("distance"):
        return a.get("movingDuration") or a.get("duration") or a.get("elapsedDuration")
    return a.get("duration") or a.get("elapsedDuration") or a.get("movingDuration")


def sync(uid, days=None):
    """Hämtar nya pass och dagliga hälsovärden. Returnerar dict med antal och eventuella varningar."""
    first = not db.get(uid, "garmin_synced")
    days = days or (120 if first else 14)
    today = dt.date.today()
    since = (today - dt.timedelta(days=days)).isoformat()
    res = {"new": 0, "seen": 0, "health_days": 0, "warnings": []}
    start = 0
    while start < 1000:
        page = _rows(_get(uid, "/activitylist-service/activities/search/activities",
                          {"start": start, "limit": 50, "startDate": since}))
        for a in page:
            ts, local = _parse_time(a)
            t = a.get("activityType") or {}
            sport = t.get("typeKey") if isinstance(t, dict) else str(t)
            res["seen"] += 1
            if analysis.add_activity(
                    uid, "garmin", a.get("activityId") or a.get("id") or ts, sport, a.get("activityName"), ts,
                    pick_duration(a), a.get("distance"),
                    a.get("averageHR") or a.get("averageHeartRate"), a.get("maxHR") or a.get("maxHeartRate"),
                    a.get("elevationGain"), a.get("avgPower") or a.get("averagePower"),
                    {k: v for k, v in a.items() if not isinstance(v, (dict, list))}, local):
                res["new"] += 1
        if len(page) < 50:
            break
        start += 50
    # hälsodata: varje källa för sig så att ett fel inte stoppar resten
    hs = (today - dt.timedelta(days=min(days, 28))).isoformat()
    te = today.isoformat()
    health = {}

    def put(date, key, val):
        if date and val is not None:
            health.setdefault(str(date)[:10], {})[key] = val
    for label, fn in (
        ("HRV", lambda: [put(r.get("calendarDate"), "hrv_ms", find(r, ["lastNightAvg", "lastNight", "weeklyAvg"]))
                         for r in _rows(_get(uid, "/hrv-service/hrv/daily/%s/%s" % (hs, te)))]),
        ("sömn", lambda: [put(r.get("calendarDate") or find(r, ["calendarDate"]), "sleep_s",
                              find(r, ["sleepTimeSeconds", "totalSleepSeconds", "sleepTimeInSeconds"]))
                          for r in _rows(_get(uid, "/sleep-service/sleep/dailySleepSummariesByDate", {"startDate": hs, "endDate": te}))]),
        ("dagssammanfattning", lambda: [(put(r.get("calendarDate"), "resting_hr", find(r, ["restingHeartRate", "restingHeartRateValue"])),
                                         put(r.get("calendarDate"), "stress", find(r, ["averageStressLevel", "avgStressLevel"])))
                                        for r in _rows(_get(uid, "/usersummary-service/v2/dailysummaries", {"startDate": hs, "endDate": te}))]),
    ):
        try:
            fn()
        except ApiError as e:
            res["warnings"].append("%s kunde inte hämtas: %s" % (label, e))
        except Exception as e:  # okänt svarsformat
            res["warnings"].append("%s kunde inte tolkas (%s)" % (label, type(e).__name__))
    for date, v in health.items():
        old = db.one("SELECT * FROM daily_health WHERE user_id=? AND date=?", (uid, date)) or {}
        db.run("INSERT OR REPLACE INTO daily_health(user_id,date,hrv_ms,sleep_s,resting_hr,stress) VALUES(?,?,?,?,?,?)",
               (uid, date, v.get("hrv_ms", old.get("hrv_ms")), v.get("sleep_s", old.get("sleep_s")),
                v.get("resting_hr", old.get("resting_hr")), v.get("stress", old.get("stress"))))
    res["health_days"] = len(health)
    try:
        hz = _get(uid, "/biometric-service/heartRateZones/v2")
        db.put(uid, "garmin_hr_zones", hz)    # klockans maxpuls är ofta en formel och skrivs inte till profilen
    except Exception as e:
        res["warnings"].append("Pulszoner kunde inte hämtas (%s)" % type(e).__name__)
    db.put(uid, "garmin_synced", time.time())
    return res
