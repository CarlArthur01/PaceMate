"""Sekunddata för pass: FIT-arkiv, tidsserier, varv och analys per intervall.

Flöde: en koppling (Garmin, Wahoo) laddar ner passets FIT-fil. store() sparar originalet i data/fit/,
tolkar alla datapunkter och varv och räknar ut nyckeltal per intervall. Serien sparas komprimerad per pass
i tabellen activity_streams.

Coachen får som standard bara brief() (en rad per pass). Behöver den mer ber den om det och får då
detail_text() (varv, intervaller, översikt per minut) eller window() (tät data för en del av passet).
"""
import bisect
import io
import json
import math
import os
import statistics
import threading
import time
import zipfile
import zlib

from . import db, fit

FIT_DIR = os.path.join(os.path.dirname(db.DB_PATH), "fit")
KIND = {0: "aktiv", 1: "vila", 2: "uppvärmning", 3: "nedvarvning", 4: "återhämtning", 5: "intervall", 6: "övrigt"}
WORK_KINDS = ("aktiv", "intervall")
ROUND = {"hr": 0, "cad": 0, "pw": 0, "temp": 0, "v": 3, "dist": 1, "alt": 1, "lat": 6, "lon": 6}
MAX_ROWS = 300            # högsta antal rader coachen får per begäran
VERSION = 7               # höjs när analysen ändras, då läses sparade FIT-filer om
_bg_lock = threading.Lock()


class NoFile(Exception):
    """Källan har ingen FIT-fil för passet (t.ex. manuellt inlagt pass eller GPX-uppladdning)."""


# ---------- inläsning ----------

def unpack(blob):
    """Garmin levererar en ZIP med FIT-filen i, Wahoo en ren FIT-fil."""
    if blob[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            names = [n for n in z.namelist() if n.lower().endswith(".fit")]
            if not names:
                raise NoFile("Filen från källan innehöll ingen FIT-fil")
            return z.read(names[0])
    if len(blob) >= 12 and blob[8:12] == b".FIT":
        return blob
    raise NoFile("Filen från källan är inte i FIT-format")


def store(uid, aid, blob):
    """Sparar originalfilen och läser in den. Returnerar sammanfattningen."""
    data = unpack(blob)
    os.makedirs(FIT_DIR, exist_ok=True)
    with open(os.path.join(FIT_DIR, "%d.fit" % aid), "wb") as f:
        f.write(data)
    return ingest(uid, aid, data)


def ingest(uid, aid, data):
    a = db.one("SELECT sport FROM activities WHERE id=?", (aid,))
    P = fit.parse_full(data)
    sport = (a or {}).get("sport") or fit.sport_of(P) or "other"
    cols = columns(P["records"], sport)
    laps = norm_laps(P["laps"], cols.get("t0"), sport)
    summ = analyse(cols, laps, sport)
    if P.get("sets"):
        summ["strength"] = fit.strength_split(P["sets"])
    db.run("DELETE FROM cache WHERE key LIKE 'hrfit:%' OR key LIKE 'hrmax:%'")     # nya data: räkna om kontrollerna
    db.run("INSERT OR REPLACE INTO activity_streams(activity_id,user_id,status,n,data,laps,summary,error,fetched) "
           "VALUES(?,?,?,?,?,?,?,?,?)", (aid, uid, "ok", len(cols["t"]), zlib.compress(json.dumps(cols).encode()),
                                         json.dumps(laps), json.dumps(summ), None, time.time()))
    return summ


def upgrade(uid):
    """Läser om arkivet en gång efter att analysen ändrats."""
    if db.get(uid, "streams_version") != VERSION:
        reingest_all(uid)
        db.put(uid, "streams_version", VERSION)


def reingest_all(uid):
    """Läser om alla sparade FIT-filer, t.ex. när analysen förbättrats. Inga nya nedladdningar."""
    n = 0
    for r in db.q("SELECT activity_id FROM activity_streams WHERE user_id=? AND status='ok'", (uid,)):
        p = os.path.join(FIT_DIR, "%d.fit" % r["activity_id"])
        if os.path.isfile(p):
            try:
                with open(p, "rb") as f:
                    ingest(uid, r["activity_id"], f.read())
                n += 1
            except (OSError, ValueError):
                pass                       # en fil som inte går att läsa just nu hoppas över
    return n


def _mark(uid, aid, status, error):
    db.run("INSERT OR REPLACE INTO activity_streams(activity_id,user_id,status,n,data,laps,summary,error,fetched) "
           "VALUES(?,?,?,0,NULL,NULL,NULL,?,?)", (aid, uid, status, error, time.time()))


def columns(recs, sport):
    """Datapunkter till kolumner: t är sekunder från start, övriga listor har None där värde saknas."""
    by_t = {}
    for r in recs:
        by_t[r["t"]] = r                      # samma sekund två gånger: sista vinner
    recs = [by_t[k] for k in sorted(by_t)]
    if not recs:
        return {"t0": None, "t": []}
    t0 = recs[0]["t"]
    cols = {"t0": t0, "t": [int(round(r["t"] - t0)) for r in recs]}
    cad_mul = 1
    if sport == "run":                       # Garmin anger löpkadens per ben: dubbla till steg per minut
        c = [r["cad"] for r in recs if r.get("cad")]
        if c and statistics.median(c) < 120:
            cad_mul = 2
    for k, d in ROUND.items():
        if not any(k in r for r in recs):
            continue
        mul = cad_mul if k == "cad" else 1
        cols[k] = [(round(r[k] * mul, d) if d else int(round(r[k] * mul))) if k in r else None for r in recs]
    return cols


def norm_laps(laps, t0, sport):
    out = []
    for i, l in enumerate(sorted(laps, key=lambda x: x["start"])):
        s = (l["start"] - t0) if t0 is not None else 0
        dur = l["timer_s"] or l["elapsed_s"] or (l["end"] - l["start"])
        span = l["elapsed_s"] or dur or 0
        v = l["v"] if l["v"] else ((l["dist"] / dur) if l["dist"] and dur else None)
        cad = l["cad"]
        if sport == "run" and cad and cad < 120:
            cad *= 2
        out.append({"n": i + 1, "s": int(round(s)), "e": int(round(s + span)), "dur": round(dur or 0, 1),
                    "dist": round(l["dist"], 1) if l["dist"] is not None else None, "v": round(v, 3) if v else None,
                    "hr": l["hr"], "hr_max": l["hr_max"], "cad": cad, "pw": l["pw"],
                    "kind": KIND.get(l["intensity"]), "trigger": l["trigger"], "step": l["step"]})
    return out


# ---------- analys ----------

def _mean(x):
    return statistics.mean(x) if x else None


def _vals(cols, k, i, j):
    return [x for x in (cols.get(k) or [])[i:j] if x is not None]


def _idx(t, s, e):
    return bisect.bisect_left(t, s), bisect.bisect_left(t, e)


def _bins(cols, k, s, e, step):
    """Medelvärde per tidsfack [s, s+step), [s+step, ...). Returnerar [(fackets start, medel)]."""
    t, xs = cols["t"], cols.get(k)
    if not xs:
        return []
    i, j = _idx(t, s, e)
    out, cur, acc = [], None, []
    for n in range(i, j):
        b = s + ((t[n] - s) // step) * step
        if b != cur:
            if acc:
                out.append((cur, statistics.mean(acc)))
            cur, acc = b, []
        if xs[n] is not None:
            acc.append(xs[n])
    if acc:
        out.append((cur, statistics.mean(acc)))
    return out


def seg(cols, s, e):
    """Nyckeltal för en del av passet, s till e sekunder från start."""
    t = cols["t"]
    i, j = _idx(t, s, e)
    if j - i < 3:
        return None
    out = {"s": int(s), "e": int(e), "dur": int(e - s)}
    dist = (cols.get("dist") or [])[i:j]
    d0 = next((x for x in dist if x is not None), None)
    d1 = next((x for x in reversed(dist) if x is not None), None)
    if d0 is not None and d1 is not None and d1 > d0:
        out["dist"] = round(d1 - d0, 1)
        out["v"] = round((d1 - d0) / max(1, t[j - 1] - t[i]), 3)
    elif _vals(cols, "v", i, j):
        out["v"] = round(_mean(_vals(cols, "v", i, j)), 3)
    hr = _vals(cols, "hr", i, j)
    if hr:
        out.update(hr=round(_mean(hr)), hr_max=max(hr), hr_min=min(hr))
        first = _vals(cols, "hr", i, _idx(t, s, s + 15)[1])
        last = _vals(cols, "hr", _idx(t, e - 15, e)[0], j)
        if first:
            out["hr_start"] = round(_mean(first))
        if last:
            out["hr_end"] = round(_mean(last))
        for n in range(i, j):
            if cols["hr"][n] is not None and cols["hr"][n] >= out["hr_max"] - 3:
                out["hr_peak_s"] = t[n] - int(s)          # sekunder till nära maxpuls
                break
        a, b = _idx(t, e + 55, e + 66)
        after = _vals(cols, "hr", a, b)
        if after and last:
            out["hr_drop60"] = round(_mean(last) - _mean(after))   # pulsfall 60 s efter
    for k in ("cad", "pw"):
        v = _vals(cols, k, i, j)
        if v:
            out[k] = round(_mean(v))
    v10 = [m for _, m in _bins(cols, "v", s + 15, e, 10)]
    if len(v10) >= 3 and _mean(v10) > 0.5:
        out["v_cv"] = round(statistics.pstdev(v10) / _mean(v10) * 100, 1)   # tempovariation i procent
    mid = (s + e) / 2.0
    h1 = [m for _, m in _bins(cols, "v", s + 15, mid, 5)]
    h2 = [m for _, m in _bins(cols, "v", mid, e, 5)]
    if h1 and h2:
        out["v_first"], out["v_second"] = round(_mean(h1), 3), round(_mean(h2), 3)
    alt = _vals(cols, "alt", i, j)
    if len(alt) > 2:
        out["gain"] = round(sum(max(0, b - a) for a, b in zip(alt, alt[1:]) if abs(b - a) < 5))
        a0 = _mean(_vals(cols, "alt", i, min(j, i + 5)))            # snitt av några punkter i början och slutet: mindre brus
        a1 = _mean(_vals(cols, "alt", max(i, j - 5), j))
        out["alt_start"], out["alt_end"] = round(a0, 1), round(a1, 1)
        if out.get("dist") and out["dist"] > 50:
            out["grade"] = round((a1 - a0) / out["dist"] * 100, 1)   # medellutning i procent, positiv uppför
    return out


def hr_peaks(cols):
    """hr_max5: högsta puls som hållits i minst 5 s (filtrerar bort enstaka spikar).
    hr_best20: högsta snittpuls under 20 sammanhängande minuter."""
    t, h = cols["t"], cols.get("hr")
    out = {}
    if not h:
        return out
    pts = [(tt, x) for tt, x in zip(t, h) if x is not None]
    best5, j = None, 0
    for i in range(len(pts)):
        while j < len(pts) and pts[j][0] - pts[i][0] <= 5:
            j += 1
        if pts[j - 1][0] - pts[i][0] >= 4:
            m = min(x for _, x in pts[i:j])
            best5 = m if best5 is None else max(best5, m)
    if best5:
        out["hr_max5"] = best5
    best20, at, j, acc = None, None, 0, 0.0
    for i in range(len(pts)):
        while j < len(pts) and pts[j][0] < pts[i][0] + 1200:
            acc += pts[j][1]
            j += 1
        if pts[j - 1][0] - pts[i][0] >= 1150:
            m = acc / (j - i)
            if best20 is None or m > best20:
                best20, at = m, pts[i][0]
        acc -= pts[i][1]
    if best20:
        out["hr_best20"] = round(best20, 1)
        out["hr_best20_at"] = at
        d = cols.get("dist")
        if d:                                   # farten under samma 20 minuter, för att kunna sålla bort mätfel
            i, j = _idx(t, at, at + 1200)
            v = [x for x in d[i:j] if x is not None]
            if len(v) > 1 and v[-1] > v[0]:
                out["hr_best20_v"] = round((v[-1] - v[0]) / 1200.0, 3)
    return out


def fastest_window(cols, seconds):
    """Snabbaste sammanhängande del på `seconds` sekunder, mätt i sträcka. (start, slut, meter) eller None."""
    t, D = cols["t"], cols.get("dist")
    if not D or not t or t[-1] < seconds * 0.98:
        return None
    last, d = 0.0, []
    for x in D:
        last = x if x is not None and x >= last else last
        d.append(last)
    best, j = None, 0
    for i in range(len(t)):
        while j < len(t) and t[j] < t[i] + seconds:
            j += 1
        if j >= len(t):
            break
        m = d[j] - d[i]
        if best is None or m > best[2]:
            best = (t[i], t[j], m)
    return best


def detect_efforts(cols, sport):
    """Hittar fartökningar när klockan inte har strukturerade varv. Jämna pass ger tom lista."""
    key = "pw" if sport == "ride" and cols.get("pw") else "v"
    if not cols.get(key) or not cols["t"]:
        return []
    T = cols["t"][-1] + 1
    grid = [None] * T
    for tt, x in zip(cols["t"], cols[key]):
        if x is not None and 0 <= tt < T:
            grid[tt] = x
    last = None
    gap = 0
    for n in range(T):                       # fyll luckor på upp till 10 s (smart inspelning)
        if grid[n] is None and last is not None and gap < 10:
            grid[n] = last
            gap += 1
        elif grid[n] is not None:
            last, gap = grid[n], 0
    W = 15
    sm = [None] * T
    acc, cnt = 0.0, 0
    for n in range(T):
        if grid[n] is not None:
            acc, cnt = acc + grid[n], cnt + 1
        if n >= W and grid[n - W] is not None:
            acc, cnt = acc - grid[n - W], cnt - 1
        if n >= W - 1 and cnt >= W // 2:
            sm[n - W // 2] = acc / cnt
    floor = {"pw": 20, "v": 2.0 if sport == "ride" else 1.4}[key]
    moving = sorted(x for x in sm if x is not None and x > floor)
    if len(moving) < 180:
        return []
    lo, hi = moving[int(len(moving) * 0.30)], moving[int(len(moving) * 0.92)]
    if hi < lo * 1.15:
        return []
    thr = lo + (hi - lo) * 0.5
    segs, start, end = [], None, None
    for n in range(T):
        on = sm[n] is not None and sm[n] >= thr
        if on:
            if start is None:
                start = n
            end = n
        elif start is not None and n - end > 8:
            segs.append((start, end + 1))
            start = None
    if start is not None:
        segs.append((start, end + 1))
    segs = [(a, b) for a, b in segs if b - a >= 20]
    # Ett långt block som bryts av en kort svacka (vätska, korsning, trafikljus) är ett block, inte två intervaller.
    merged = []
    for a, b in segs:
        if merged and a - merged[-1][1] <= 60 and b - a >= 300 and merged[-1][1] - merged[-1][0] >= 300:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    # Runt ett långt block (test, tempo) är korta fartökningar stegringslopp, inte arbetsdelar.
    if merged and max(b - a for a, b in merged) >= 600:
        merged = [(a, b) for a, b in merged if b - a >= 180]
    return merged[:40]


def analyse(cols, laps, sport):
    t = cols["t"]
    summ = {"sport": sport, "fields": [k for k in ROUND if k in cols]}
    if not t:
        return summ
    summ["dur"] = t[-1]
    summ["whole"] = seg(cols, 0, t[-1] + 1)
    summ.update(hr_peaks(cols))
    if sport == "run":                          # längsta sträcka på 20, 30, 40 och 60 sammanhängande minuter
        summ["best_win"] = {str(s): round(w[2]) for s in (1200, 1800, 2400, 3600) for w in [fastest_window(cols, s)] if w}
    tmp = sorted(x for x in cols.get("temp") or [] if x is not None)
    if tmp:
        summ["temp_med"] = tmp[len(tmp) // 2]      # klockans givare: visar några grader över lufttemperaturen
    structured = len(laps) >= 2 and any(l["kind"] not in (None, "aktiv") for l in laps)
    if structured:
        summ["work_source"] = "varv från klockans strukturerade pass"
        spans = [(l["s"], l["e"]) for l in laps if l["kind"] in WORK_KINDS and l["e"] - l["s"] >= 15]
    else:
        summ["work_source"] = "fartökningar som appen hittat i datan"
        spans = detect_efforts(cols, sport)
    work = [w for w in (seg(cols, a, b) for a, b in spans) if w]
    summ["work"] = work
    if len(work) >= 2:
        def m(k):
            v = [w[k] for w in work if w.get(k) is not None]
            return round(_mean(v), 3) if v else None
        summ["work_avg"] = {k: m(k) for k in ("dur", "dist", "v", "hr", "hr_max", "hr_drop60", "v_cv")}
    if len(work) < 2 and t[-1] >= 1200:      # jämnt pass: pulsdrift mellan första och andra halvan
        s0 = min(600, int(t[-1] * 0.15))
        mid = (s0 + t[-1]) // 2
        a, b = seg(cols, s0, mid), seg(cols, mid, t[-1] + 1)
        if a and b and a.get("v") and b.get("v") and a.get("hr") and b.get("hr"):
            e1, e2 = a["v"] / a["hr"], b["v"] / b["hr"]
            summ["decoupling_pct"] = round((e1 - e2) / e1 * 100, 1)
            summ["halves"] = [a, b]
    return summ


# ---------- åtkomst ----------

def _row(uid, aid):
    """Sekunddata för passet eller för en dubblett av samma pass från en annan källa."""
    ids = [aid]
    a = db.one("SELECT duplicate_of FROM activities WHERE id=? AND user_id=?", (aid, uid))
    if a and a["duplicate_of"]:
        ids.append(a["duplicate_of"])
    ids += [x["id"] for x in db.q("SELECT id FROM activities WHERE user_id=? AND duplicate_of=?", (uid, ids[-1]))]
    for i in ids:
        r = db.one("SELECT * FROM activity_streams WHERE activity_id=? AND user_id=? AND status='ok'", (i, uid))
        if r:
            return r
    return None


def summary(uid, aid):
    r = _row(uid, aid)
    return json.loads(r["summary"]) if r and r["summary"] else None


def load(uid, aid):
    """(kolumner, varv) eller (None, None)."""
    r = _row(uid, aid)
    if not r or not r["data"]:
        return None, None
    return json.loads(zlib.decompress(r["data"]).decode()), json.loads(r["laps"] or "[]")


def pending(uid, sources):
    """Antal pass från källorna som ännu saknar sekunddata."""
    if not sources:
        return 0
    return db.one("SELECT COUNT(*) n FROM activities a LEFT JOIN activity_streams s ON s.activity_id=a.id "
                  "WHERE a.user_id=? AND a.source IN (%s) AND s.activity_id IS NULL" % ",".join("?" * len(sources)),
                  (uid, *sources))["n"]


def status(uid):
    rows = db.q("SELECT status, COUNT(*) n FROM activity_streams WHERE user_id=? GROUP BY status", (uid,))
    return {r["status"]: r["n"] for r in rows}


# ---------- data till passidan ----------

def payload(uid, aid, max_points=3000):
    """Tidsserier för grafer, glesade till högst max_points punkter, plus varv och analys."""
    r = _row(uid, aid)
    if not r:
        s = db.one("SELECT status, error FROM activity_streams WHERE activity_id=?", (aid,))
        return {"available": False, "status": s["status"] if s else "pending", "error": s["error"] if s else None}
    cols, laps = load(uid, aid)
    S = json.loads(r["summary"] or "{}")
    t = cols["t"]
    if not t:
        return {"available": False, "status": "empty"}
    step = max(1, int(math.ceil((t[-1] + 1) / float(max_points))))
    keys = [k for k in ROUND if k in cols]
    out = {k: [] for k in ["t"] + keys}
    if step == 1:
        out["t"] = list(t)
        for k in keys:
            out[k] = list(cols[k])
    else:
        i, n = 0, len(t)
        while i < n:
            b = t[i] // step
            j = i
            while j < n and t[j] // step == b:
                j += 1
            out["t"].append(b * step)
            for k in keys:
                v = [x for x in cols[k][i:j] if x is not None]
                if not v:
                    out[k].append(None)
                elif k in ("dist", "lat", "lon"):
                    out[k].append(v[-1])
                else:
                    out[k].append(round(statistics.mean(v), ROUND[k]) if ROUND[k] else int(round(statistics.mean(v))))
            i = j
    out.update(available=True, step=step, n=len(t), laps=laps, sport=S.get("sport"), work=S.get("work") or [],
               work_source=S.get("work_source"), decoupling_pct=S.get("decoupling_pct"), halves=S.get("halves"),
               whole=S.get("whole"))
    return out


# ---------- text till coachen ----------

def _pace(v, sport):
    if not v:
        return "?"
    if sport == "ride":
        return "%.1f km/h" % (v * 3.6)
    s = 1000.0 / v
    if s > 1200:
        return "stillastående"
    return "%d:%02d/km" % (s // 60, round(s % 60) if round(s % 60) < 60 else 59)


def _dur(s):
    s = int(round(s or 0))
    return "%d:%02d" % (s // 60, s % 60) if s < 3600 else "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)


def _work_line(w, sport, n=None):
    p = []
    p.append("%s%s–%s (%s)" % ("%d. " % n if n else "", _dur(w["s"]), _dur(w["e"]), _dur(w["dur"])))
    if w.get("dist"):
        p.append("%.2f km" % (w["dist"] / 1000))
    p.append(_pace(w.get("v"), sport))
    if w.get("hr"):
        p.append("puls start %s slut %s snitt %s max %s" % (w.get("hr_start", "?"), w.get("hr_end", "?"), w["hr"], w["hr_max"]))
    if w.get("hr_peak_s") is not None:
        p.append("nära max efter %d s" % w["hr_peak_s"])
    if w.get("hr_drop60") is not None:
        p.append("pulsfall 60 s efter %d slag" % w["hr_drop60"])
    if w.get("v_first") and w.get("v_second"):
        p.append("första/andra halvan %s / %s" % (_pace(w["v_first"], sport), _pace(w["v_second"], sport)))
    if w.get("v_cv") is not None:
        p.append("tempovariation %.1f %%" % w["v_cv"])
    if w.get("grade") is not None:
        p.append("höjd %+.0f m (%.0f → %.0f), lutning %+.1f %%" % (w["alt_end"] - w["alt_start"], w["alt_start"], w["alt_end"], w["grade"]))
    elif w.get("gain"):
        p.append("stigning %d m" % w["gain"])
    if w.get("cad"):
        p.append("kadens %d" % w["cad"])
    if w.get("pw"):
        p.append("%d W" % w["pw"])
    return ", ".join(p)


def brief(uid, aid):
    """En kort rad om passets innehåll, eller None om sekunddata saknas."""
    S = summary(uid, aid)
    if not S:
        return None
    sport, w = S.get("sport"), S.get("work") or []
    if len(w) >= 2:
        A = S["work_avg"]
        s = "%d arbetsdelar (%s), i snitt %s min i %s, puls snitt %s max %s" % (
            len(w), "varv" if S["work_source"].startswith("varv") else "upptäckta", _dur(A["dur"]), _pace(A["v"], sport),
            round(A["hr"]) if A.get("hr") else "?", round(A["hr_max"]) if A.get("hr_max") else "?")
        if A.get("hr_drop60") is not None:
            s += ", pulsfall 60 s efter %d slag" % round(A["hr_drop60"])
        return s
    if len(w) == 1:
        return "ett längre block %s" % _work_line(w[0], sport)
    if S.get("decoupling_pct") is not None:
        return "jämnt pass, pulsdrift %+.1f %% (fart per pulsslag, andra halvan mot första)" % S["decoupling_pct"]
    return "sekunddata finns"


def detail_text(uid, aid):
    a = db.one("SELECT * FROM activities WHERE id=? AND user_id=?", (aid, uid))
    cols, laps = load(uid, aid)
    if not a:
        return "Pass %s finns inte." % aid
    if not cols:
        return "Pass %d (%s %s) har ingen sekunddata ännu." % (aid, a["date"], a["name"])
    S = summary(uid, aid) or {}
    sport = a["sport"]
    L = ["PASS %d: %s %s, %s%s. %d datapunkter med %s." % (
        aid, a["date"], a["name"], _dur(a["duration_s"]), (", %.2f km" % (a["distance_m"] / 1000)) if a["distance_m"] else "",
        len(cols["t"]), ", ".join(S.get("fields", [])))]
    if laps:
        L.append("Varv (nr, typ, tid, sträcka, fart, puls snitt/max, kadens):")
        for l in laps[:40]:
            L.append("  %d %s %s %s %s %s/%s %s" % (l["n"], l["kind"] or "-", _dur(l["dur"]),
                                                   ("%.2f km" % (l["dist"] / 1000)) if l["dist"] else "-", _pace(l["v"], sport),
                                                   l["hr"] or "-", l["hr_max"] or "-", l["cad"] or "-"))
        if len(laps) > 40:
            L.append("  ... %d varv till" % (len(laps) - 40))
    w = S.get("work") or []
    if w:
        L.append("Arbetsdelar (%s):" % S["work_source"])
        L += ["  " + _work_line(x, sport, n + 1) for n, x in enumerate(w)]
    if S.get("decoupling_pct") is not None:
        L.append("Pulsdrift: %+.1f %% (%s mot %s)." % (S["decoupling_pct"], _work_line(S["halves"][0], sport), _work_line(S["halves"][1], sport)))
    step = max(60, int(math.ceil((cols["t"][-1] + 1) / float(MAX_ROWS) / 60.0)) * 60)
    L.append("Översikt per %d s (min: puls, fart, kadens%s):" % (step, (", watt" if cols.get("pw") else "") + (", höjd m" if cols.get("alt") else "")))
    L.append("; ".join(_row_text(cols, s, step, sport, minutes=True) for s in range(0, cols["t"][-1] + 1, step)))
    return "\n".join(L)


def _row_text(cols, s, step, sport, minutes=False):
    e = s + step
    i, j = _idx(cols["t"], s, e)
    hr = _vals(cols, "hr", i, j)
    v = _vals(cols, "v", i, j)
    cad = _vals(cols, "cad", i, j)
    pw = _vals(cols, "pw", i, j)
    alt = _vals(cols, "alt", i, j)
    head = ("%d" % (s // 60)) if minutes else _dur(s)
    parts = [str(round(_mean(hr))) if hr else "-", _pace(_mean(v), sport).replace("/km", "") if v else "-",
             str(round(_mean(cad))) if cad else "-"]
    if cols.get("pw"):
        parts.append(str(round(_mean(pw))) if pw else "-")
    if cols.get("alt"):
        parts.append(("%.0f" % _mean(alt)) if alt else "-")
    return head + ": " + " ".join(parts)


def window(uid, aid, s, e, step=None):
    """Tät data för en del av passet. step i sekunder, höjs automatiskt så att det blir högst MAX_ROWS rader."""
    cols, _ = load(uid, aid)
    if not cols:
        return "Pass %s har ingen sekunddata." % aid
    a = db.one("SELECT sport FROM activities WHERE id=?", (aid,))
    sport = a["sport"] if a else "run"
    s = max(0, int(s or 0))
    e = min(cols["t"][-1] + 1, int(e if e is not None else cols["t"][-1] + 1))
    if e <= s:
        return "Tomt tidsintervall."
    step = max(1, int(step or 1), int(math.ceil((e - s) / float(MAX_ROWS))))
    L = ["PASS %d %s–%s, var %d s (tid: puls, fart, kadens%s):" % (aid, _dur(s), _dur(e), step, (", watt" if cols.get("pw") else "") + (", höjd m" if cols.get("alt") else ""))]
    L.append("; ".join(_row_text(cols, x, step, sport) for x in range(s, e, step)))
    return "\n".join(L)


def need_text(uid, needs):
    """Svar på coachens begäran om passdata. needs: [{"pass": id, "from_s": .., "to_s": .., "step_s": ..}]."""
    out = []
    for n in (needs or [])[:3]:
        if not isinstance(n, dict):
            continue
        try:
            aid = int(n.get("pass") or n.get("id"))
        except (TypeError, ValueError):
            continue
        if n.get("from_s") is not None or n.get("to_s") is not None:
            try:
                out.append(window(uid, aid, n.get("from_s"), n.get("to_s"), n.get("step_s")))
            except (TypeError, ValueError):
                out.append("Ogiltigt tidsintervall för pass %d." % aid)
        else:
            out.append(detail_text(uid, aid))
    return "\n\n".join(out) or "Inga giltiga pass i begäran."


# ---------- hämtning ----------

def fetch_missing(uid, connectors, limit=10, pause=0.3):
    """Laddar ner FIT-filer för pass som saknar sekunddata, nyaste först. Misslyckade försöks igen efter ett dygn."""
    res = {"ok": 0, "none": 0, "errors": 0, "error": None}
    srcs = [s for s, m in connectors.items() if hasattr(m, "download_fit")]
    if not srcs or limit <= 0:
        return res
    rows = db.q("SELECT a.* FROM activities a LEFT JOIN activity_streams s ON s.activity_id=a.id "
                "WHERE a.user_id=? AND a.source IN (%s) AND (s.activity_id IS NULL OR (s.status='error' AND s.fetched<?)) "
                "ORDER BY a.start_utc DESC LIMIT ?" % ",".join("?" * len(srcs)), (uid, *srcs, time.time() - 86400, limit))
    for a in rows:
        try:
            blob = connectors[a["source"]].download_fit(uid, a)
            if not blob:
                raise NoFile("Källan har ingen fil för passet")
            store(uid, a["id"], blob)
            res["ok"] += 1
        except NoFile as e:
            _mark(uid, a["id"], "none", str(e))
            res["none"] += 1
        except Exception as e:
            _mark(uid, a["id"], "error", str(e)[:300])
            res["errors"] += 1
            res["error"] = str(e)[:200]
            if getattr(e, "code", None) in (401, 403, 429):
                break                       # nyckel eller anropsgräns: försök igen nästa synk
        if pause:
            time.sleep(pause)
    return res


def backfill_async(uid, connectors, limit=500):
    """Hämtar äldre pass i bakgrunden så att synken inte behöver vänta. Körs en åt gången."""
    def run():
        if not _bg_lock.acquire(blocking=False):
            return
        try:
            r = fetch_missing(uid, connectors, limit)
            r["ts"] = time.time()
            db.put(uid, "streams_backfill", r)
        except Exception as e:
            db.put(uid, "streams_backfill", {"error": str(e)[:200], "ts": time.time()})
        finally:
            _bg_lock.release()
    th = threading.Thread(target=run, daemon=True)
    th.start()
    return th
