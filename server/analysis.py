"""Inläsning av pass till gemensam modell samt analys av användarens träningsmönster."""
import datetime as dt
import json
import statistics
import time

from . import db

WEEKDAYS = ["måndag", "tisdag", "onsdag", "torsdag", "fredag", "lördag", "söndag"]
SPORT_NAMES = {"run": "löpning", "ride": "cykling", "strength": "styrka", "other": "övrigt"}


def norm_sport(s):
    s = (s or "").lower()
    if any(k in s for k in ("run", "löp", "lop", "jog", "treadmill", "track")):
        return "run"
    if any(k in s for k in ("cycl", "bik", "ride", "cykl", "spin")):
        return "ride"
    if any(k in s for k in ("strength", "styrk", "weight", "gym", "hiit", "training")):
        return "strength"
    return "other"


def max_hr(uid):
    """Maxpuls: din egen inmatning, annars den högsta pulsen du hållit i 5 s i löp- eller cykelpass senaste året.
    Klockans inställda maxpuls används inte: den är ofta en formel (220 minus ålder) och kan ligga långt från din."""
    p = db.profile(uid)
    if p.get("max_hr"):
        return float(p["max_hr"])
    o = observed_max_hr(uid)
    if o:
        return float(o["hr"])
    r = db.one("SELECT MAX(max_hr) m FROM activities WHERE user_id=? AND max_hr BETWEEN 120 AND 230 AND sport IN ('run','ride')", (uid,))
    return float(r["m"]) if r and r["m"] else None


def observed_max_hr(uid, days=365):
    """{"hr", "activity_id", "date"} för den högsta pulsen som hållits i 5 s, eller None."""
    key = "hrmax:%d" % uid
    c = db.cache_get(key, 600)
    if c is not None:
        return c or None
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    best = None
    for r in db.q("SELECT s.activity_id, s.summary, a.date FROM activity_streams s JOIN activities a ON a.id=s.activity_id "
                  "WHERE s.user_id=? AND s.status='ok' AND a.sport IN ('run','ride') AND a.date>=?", (uid, since)):
        try:
            v = json.loads(r["summary"] or "{}").get("hr_max5")
        except ValueError:
            v = None
        if v and 120 < v < 230 and (best is None or v > best["hr"]):
            best = {"hr": v, "activity_id": r["activity_id"], "date": r["date"]}
    db.cache_put(key, best or {})
    return best


def classify(sport, avg_hr, mhr):
    """Grov zon för hela passet utifrån snittpuls. Används bara när tid i zoner saknas."""
    if sport == "strength":
        return "styrka"
    if not avg_hr or not mhr:
        return None
    f = avg_hr / mhr
    if f < 0.80:
        return "Z1"
    if f < 0.88:
        return "Z2"
    return "Z3"


KEY_LABELS = ("VO2MAX", "ANAEROBIC_CAPACITY", "LACTATE_THRESHOLD", "SPEED", "SPRINT")   # nyckelpass
INTERVAL_LABELS = ("VO2MAX", "ANAEROBIC_CAPACITY", "SPEED", "SPRINT")
EASY_LABELS = ("RECOVERY", "AEROBIC_BASE")


def deep_find(obj, names, depth=0):
    if depth > 6 or obj is None:
        return None
    if isinstance(obj, dict):
        for n in names:
            if obj.get(n) is not None and not isinstance(obj[n], (dict, list)):
                return obj[n]
        for v in obj.values():
            r = deep_find(v, names, depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj[:6]:
            r = deep_find(v, names, depth + 1)
            if r is not None:
                return r
    return None


def garmin_zones(uid):
    """Klockans egna pulszoner för löpning (annars standardzonerna): golv för zon 1-5, maxpuls, vilopuls, tröskelpuls."""
    g = db.get(uid, "garmin_hr_zones")
    rows = [r for r in (g if isinstance(g, list) else [g] if isinstance(g, dict) else []) if isinstance(r, dict) and r.get("zone1Floor")]
    row = next((r for r in rows if str(r.get("sport", "")).upper() == "RUNNING"), None) or next(iter(rows), None)
    if not row:
        return None
    try:
        floors = [int(row["zone%dFloor" % k]) for k in range(1, 6)]
    except (KeyError, TypeError, ValueError):
        return None
    return {"floors": floors, "max": row.get("maxHeartRateUsed"), "rest": row.get("restingHeartRateUsed"),
            "lthr": row.get("lactateThresholdHeartRateUsed"), "method": row.get("trainingMethod"), "sport": row.get("sport")}


def _zone_spans(raw, floors, act_max):
    """[(lägsta puls, högsta puls, sekunder)] för klockans fem zoner i ett pass. Jämn fördelning inom varje zon antas."""
    top = max(float(act_max or 0), floors[4] + 1)
    out = []
    for k in range(5):
        sec = float(raw.get("hrTimeInZone_%d" % (k + 1)) or 0)
        lo = floors[k]
        hi = (floors[k + 1] - 1) if k < 4 else top
        if act_max:
            hi = min(hi, float(act_max))
        if sec > 0 and hi >= lo:
            out.append((float(lo), float(hi), sec))
    return out


def top_mean_hr(raw, floors, act_max, seconds=1200):
    """Snittpuls under passets hårdaste 20 minuter, uppskattad från tid i klockans zoner."""
    spans = _zone_spans(raw, floors, act_max)
    if sum(s for _, _, s in spans) < seconds:
        return None
    need, acc = float(seconds), 0.0
    for lo, hi, sec in reversed(spans):
        take = min(need, sec)
        frac = take / sec
        acc += take * (hi - (hi - lo) * frac / 2.0)
        need -= take
        if need <= 0:
            break
    return acc / seconds


def split_by_cuts(raw, floors, act_max, cuts):
    """Sekunder under, mellan och över två pulsgränser, räknat från tid i klockans zoner."""
    out = [0.0, 0.0, 0.0]
    for lo, hi, sec in _zone_spans(raw, floors, act_max):
        width = max(1.0, hi - lo + 1)
        for b, (a, c) in enumerate(((-1e9, cuts[0]), (cuts[0], cuts[1]), (cuts[1], 1e9))):
            ov = max(0.0, min(hi + 1, c) - max(lo, a))
            out[b] += sec * ov / width
    return tuple(out)


THRESHOLD_WORDS = ("tröskel", "threshold", "tempo")


def hr_evidence(uid, t_pace=None, days=90):
    """Pass där du hållit hög puls i 20 sammanhängande minuter, ur sekunddatan. Varje värde är en undre gräns för
    tröskelpulsen: tröskelpulsen enligt Friel är snittet under 20 minuter av en maximal 30-minutersinsats, och ett
    vanligt pass är sällan maximalt. Varma pass (klockan över 25 °C) räknas bort, eftersom värme driver upp pulsen utan
    att tröskeln ändras. Fönster där farten är långt under tröskelfart räknas bort, eftersom hög puls på låg fart oftast
    är mätfel (pulsen låser sig på stegfrekvensen)."""
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    t_pace = t_pace or (db.cache_get("tpace:%d" % uid, 7 * 86400) or {}).get("v")
    out = []
    for r in db.q("SELECT s.summary, a.id, a.date, a.name FROM activity_streams s JOIN activities a ON a.id=s.activity_id "
                  "WHERE s.user_id=? AND s.status='ok' AND a.sport='run' AND a.duplicate_of IS NULL AND a.date>=?", (uid, since)):
        try:
            sm = json.loads(r["summary"] or "{}")
        except ValueError:
            continue
        v, sp = sm.get("hr_best20"), sm.get("hr_best20_v")
        if not v or (sm.get("temp_med") or 0) > 25 or not sp:
            continue
        pace = 1000.0 / sp
        if t_pace and pace > t_pace * 1.12:
            continue
        out.append({"hr": v, "date": r["date"], "id": r["id"], "name": r["name"], "pace": round(pace, 1)})
    return sorted(out, key=lambda x: -x["hr"])


def lthr_info(uid, t_pace=None):
    """Tröskelpuls (LT2) och hur den är framtagen. Räknas om varje gång ur all data, så den följer din form.

    1. Ditt eget värde under Inställningar går alltid före.
    2. Annars vägs tröskeltestet ihop med passen där du hållit hög puls i 20 minuter (hr_evidence). Mittvärdet av de tre
       högsta är en robust undre gräns. Tröskelpulsen blir det högsta av testet och den gränsen, så ett test där du inte
       tog i fullt drar inte ned värdet.
    3. Utan sekunddata: klockans mätning, tid i zoner eller procent av maxpuls som tidigare."""
    p = db.profile(uid)
    g = garmin_zones(uid)
    mhr = max_hr(uid)
    t = db.get(uid, "threshold_test") or {}
    own = p.get("lthr") and not (p.get("lthr_source") == "test" and t.get("lthr") == p["lthr"])
    if own:
        return {"lthr": float(p["lthr"]), "source": "angiven av dig", "confidence": "hög", "n": None, "evidence": []}
    ev = hr_evidence(uid, t_pace)
    test = None
    if t.get("lthr") and t.get("date") and (dt.date.today() - dt.date.fromisoformat(t["date"])).days <= 120:
        test = t["lthr"]
    lb = None
    if ev:
        top = [e["hr"] for e in ev[:3]]
        lb = round(sorted(top)[len(top) // 2])
    if test or lb:
        val = max(test or 0, lb or 0)
        parts = []
        if test:
            parts.append("tröskeltestet %s gav %d" % (t["date"], test))
        if lb:
            parts.append("dina pass visar att du hållit minst %d i 20 minuter (%s)" % (
                lb, ", ".join("%d den %s" % (round(e["hr"]), e["date"][5:]) for e in ev[:3])))
        conf = "hög" if test and lb and abs(test - lb) <= 3 else "medel"
        if test and lb and lb > test + 1:
            parts.append("så testet var troligen inte maximalt")
        return {"lthr": float(val), "source": "; ".join(parts), "confidence": conf, "n": len(ev), "evidence": ev[:6], "test": test, "lower_bound": lb}
    if g and g.get("lthr") and 120 < float(g["lthr"]) < 215:
        return {"lthr": float(g["lthr"]), "source": "uppmätt av klockan", "confidence": "hög", "n": None, "evidence": []}
    since = (dt.date.today() - dt.timedelta(days=120)).isoformat()
    thr, other = [], []
    if g:
        for a in db.q("SELECT date, name, raw, max_hr FROM activities WHERE user_id=? AND sport='run' AND duplicate_of IS NULL "
                      "AND date>=? AND raw IS NOT NULL ORDER BY date DESC", (uid, since)):
            try:
                raw = json.loads(a["raw"])
            except ValueError:
                continue
            label = str(raw.get("trainingEffectLabel") or "").upper()
            v = top_mean_hr(raw, g["floors"], a["max_hr"])
            if not v:
                continue
            if label == "LACTATE_THRESHOLD" or any(w in (a["name"] or "").lower() for w in THRESHOLD_WORDS[:2]):
                thr.append((v, a["date"]))
            elif label in ("VO2MAX", "ANAEROBIC_CAPACITY"):
                other.append((v * 0.97, a["date"]))
    lo, hi = (0.80 * mhr, 0.94 * mhr) if mhr else (120.0, 215.0)
    if thr:
        vals = sorted(v for v, _ in thr)[-3:]
        est = sorted(vals)[len(vals) // 2]
        return {"lthr": round(max(lo, min(hi, est))), "confidence": "låg", "n": len(thr), "evidence": [],
                "source": "grov skattning från klockans tid i zoner i %d tröskelpass" % len(thr)}
    if len(other) >= 2:
        est = sorted(v for v, _ in other)[len(other) // 2]
        return {"lthr": round(max(lo, min(hi, est))), "confidence": "låg", "n": len(other), "evidence": [],
                "source": "grov skattning från dina intervallpass"}
    if mhr:
        rest = (g or {}).get("rest")
        est = (rest + 0.82 * (mhr - rest)) if rest else 0.88 * mhr
        return {"lthr": round(est), "confidence": "låg", "n": None, "evidence": [],
                "source": "grov skattning från maxpuls%s" % (" och vilopuls" if rest else "")}
    return {"lthr": None, "source": None, "confidence": "låg", "n": None, "evidence": []}


def est_lthr(uid):
    return lthr_info(uid)["lthr"]


def zones_from_hist(hist, lthr, mhr=None):
    """hist: {puls: sekunder}. Sekunder i (låg, mellan, hög): under 90 %, 90-100 % och över 100 % av tröskelpuls."""
    if not hist or not (lthr or mhr):
        return None
    a, b = (0.90 * lthr, 1.0 * lthr) if lthr else (0.80 * mhr, 0.88 * mhr)
    z = [0.0, 0.0, 0.0]
    for hr, sec in hist.items():
        z[0 if float(hr) < a else 1 if float(hr) < b else 2] += sec
    return tuple(z)


def assess(sport, duration_s, avg_hr, lthr, raw=None, zones=None, floors=None):
    """Bedömer ett pass som lugnt, medel eller hårt och vilken typ det är.

    Bygger på klockans egen bedömning av passet (Garmins träningseffekt), tid i zoner när pulsserie finns,
    och snittpuls i förhållande till tröskelpuls. Snittpuls ensam avgör aldrig: ett intervallpass har låg
    snittpuls på grund av vilorna men är hårt.
    intensity: Z1 lugnt, Z2 medel eller tröskel, Z3 intervaller över tröskel. hard = nyckelpass.
    """
    raw = raw if isinstance(raw, dict) else {}
    d = float(duration_s or 0)
    if sport == "strength":
        return {"intensity": "styrka", "hard": 0, "structure": "styrka", "z": None}
    A = _assess(sport, d, avg_hr, lthr, raw, zones)
    if floors and lthr and raw.get("hrTimeInZone_1") is not None:       # tid under, mellan och över trösklarna i dina egna zoner
        z = split_by_cuts(raw, floors, raw.get("maxHR"), (0.90 * lthr, 1.0 * lthr))
        if sum(z) > 60:
            A["z"] = z
    return A


def _assess(sport, d, avg_hr, lthr, raw, zones):
    label = str(raw.get("trainingEffectLabel") or "").upper()
    f = (avg_hr / lthr) if (avg_hr and lthr) else None
    g45 = float(raw.get("hrTimeInZone_4") or 0) + float(raw.get("hrTimeInZone_5") or 0)
    if label in INTERVAL_LABELS:
        hi = min(d, max(g45, 0.2 * d))
        return {"intensity": "Z3", "hard": 1, "structure": "intervaller", "z": (d - hi, 0.0, hi)}
    if label == "LACTATE_THRESHOLD":
        return {"intensity": "Z2", "hard": 1, "structure": "tröskel", "z": (0.25 * d, 0.75 * d, 0.0)}
    if label == "TEMPO":
        return {"intensity": "Z2", "hard": 1 if d >= 3600 else 0, "structure": "tempo", "z": (0.3 * d, 0.7 * d, 0.0)}
    if zones and sum(zones) > 60:
        lo, mid, hi = zones
        tot = sum(zones)
        if hi >= 240:
            return {"intensity": "Z3", "hard": 1, "structure": "intervaller" if lo >= 0.3 * tot else "hårt", "z": zones}
        if mid + hi >= 900 and mid + hi >= 0.25 * tot:
            return {"intensity": "Z2", "hard": 1 if mid + hi >= 1200 else 0, "structure": "tröskel eller tempo", "z": zones}
        return {"intensity": "Z1", "hard": 0, "structure": "lugnt", "z": zones}
    if f is not None:
        if f >= 0.97:
            return {"intensity": "Z2", "hard": 1, "structure": "tröskel", "z": (0.2 * d, 0.8 * d, 0.0)}
        if f >= 0.90:      # distanspass i för hög puls: mellanzonen
            return {"intensity": "Z2", "hard": 0, "structure": "distans i tempozon", "z": (0.4 * d, 0.6 * d, 0.0)}
        return {"intensity": "Z1", "hard": 0, "structure": "lugnt", "z": (d, 0.0, 0.0)}
    if label in EASY_LABELS:
        return {"intensity": "Z1", "hard": 0, "structure": "lugnt", "z": (d, 0.0, 0.0)}
    return {"intensity": None, "hard": 0, "structure": None, "z": None}


def session_load(sport, duration_s, avg_hr, mhr, zones=None):
    """Beskrivande belastningspoäng: minuter viktade med intensitet. Ingen skadeprognos."""
    mins = (duration_s or 0) / 60.0
    if zones:
        rest = max(0.0, (duration_s or 0) - sum(zones))
        return round((zones[0] * 1.5 + zones[1] * 3 + zones[2] * 5 + rest) / 60.0, 1)
    if avg_hr and mhr:
        f = max(0.5, min(1.0, avg_hr / mhr))
        w = 1 + 4 * max(0.0, f - 0.6) / 0.4   # 1 vid lugnt, upp till 5 vid max
    else:
        w = {"run": 2.0, "ride": 1.7, "strength": 1.5}.get(sport, 1.2)
    return round(mins * w, 1)


def add_activity(uid, source, source_id, sport, name, start_utc, duration_s, distance_m=None,
                 avg_hr=None, max_hr_v=None, elev_m=None, avg_power=None, raw=None, local_dt=None, hr_hist=None):
    """Lägger in ett pass. Returnerar id för nytt pass, annars None (fanns redan)."""
    if not start_utc or not duration_s or duration_s < 120:
        return None
    if db.one("SELECT 1 FROM activities WHERE user_id=? AND source=? AND source_id=?", (uid, source, str(source_id))):
        return None
    if local_dt is None:
        local_dt = dt.datetime.fromtimestamp(start_utc)
    sport = norm_sport(sport)
    dup = db.one("SELECT id FROM activities WHERE user_id=? AND duplicate_of IS NULL AND ABS(start_utc-?)<600 "
                 "AND ABS(duration_s-?)<=?*0.15", (uid, start_utc, duration_s, duration_s))
    mhr = max_hr(uid) or (max_hr_v if max_hr_v and max_hr_v > 150 else None)
    lthr = est_lthr(uid)
    gz = garmin_zones(uid)
    A = assess(sport, duration_s, avg_hr, lthr, raw, zones_from_hist(hr_hist, lthr, mhr), gz["floors"] if gz else None)
    z = A["z"] or (None, None, None)
    aid = db.run(
        "INSERT INTO activities(user_id,source,source_id,sport,name,start_utc,date,weekday,hour,duration_s,"
        "distance_m,avg_hr,max_hr,elev_m,avg_power,intensity,load,duplicate_of,raw,hard,structure,z1_s,z2_s,z3_s) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (uid, source, str(source_id), sport, name or SPORT_NAMES[sport].capitalize(), start_utc,
         local_dt.strftime("%Y-%m-%d"), local_dt.weekday(), local_dt.hour, duration_s, distance_m, avg_hr, max_hr_v,
         elev_m, avg_power, A["intensity"], session_load(sport, duration_s, avg_hr, mhr, A["z"]),
         dup["id"] if dup else None, json.dumps(raw)[:20000] if raw is not None else None,
         A["hard"], A["structure"], z[0], z[1], z[2]))
    if dup:
        return None
    match_plan(uid, aid)
    return aid


# Muskelgrupper för styrkepass. Core räknas inte i återhämtningsreglerna: bålen tål att tränas oftare.
GROUPS = ("legs", "push", "pull", "core")
GROUP_LABELS = {"legs": "Ben", "push": "Push", "pull": "Pull", "core": "Bål"}
GROUP_HINTS = {"legs": "knäböj, marklyft, utfall, vader", "push": "bröst, axlar, triceps", "pull": "rygg, biceps", "core": "mage, sidoplanka, rotation"}
KIND_GROUPS = {"strength_legs": {"legs"}, "strength_push": {"push"}, "strength_pull": {"pull"}, "strength_upper": {"push", "pull"}}
_OLD = {"legs": ["legs"], "full": ["legs", "push", "pull"], "upper": ["push", "pull"], "core": ["core"], "other": []}
STRENGTH_LABELS = GROUP_LABELS          # bakåtkompatibelt namn


def _norm_groups(v):
    """Sparat val till lista av grupper. Äldre val (en sträng) räknas om."""
    if isinstance(v, str):
        return list(_OLD.get(v, [v] if v in GROUPS else []))
    if isinstance(v, list):
        return [g for g in GROUPS if g in v]
    return None


def strength_info(uid, aid):
    """Vilka muskelgrupper ett styrkepass tränade och varifrån uppgiften kommer: du, klockan eller planen."""
    own = _norm_groups((db.get(uid, "strength_kinds", {}) or {}).get(str(aid)))
    det = None
    r = db.one("SELECT summary FROM activity_streams WHERE activity_id=? AND status='ok'", (aid,))
    try:
        det = (json.loads(r["summary"]).get("strength") if r and r["summary"] else None)
    except ValueError:
        pass
    plan = db.one("SELECT kind FROM plan_sessions WHERE activity_id=?", (aid,))
    if own:
        groups, src = own, "du"
    elif det and det.get("groups"):
        groups, src = [g for g in GROUPS if g in det["groups"]], "klockan"
    elif plan and plan["kind"] in KIND_GROUPS:
        groups, src = [g for g in GROUPS if g in KIND_GROUPS[plan["kind"]]], "planen"
    else:
        groups, src = [], None
    return {"groups": groups, "source": src, "detected": det}


def strength_groups(uid, aid):
    return set(strength_info(uid, aid)["groups"])


def strength_kind(uid, aid, planned=None):
    """Huvudtyp för äldre kod: strength_legs om benen tränades, annars push/pull/upper, annars strength_other."""
    g = strength_groups(uid, aid) or (KIND_GROUPS.get(planned) or set())
    if "legs" in g:
        return "strength_legs"
    if {"push", "pull"} <= g:
        return "strength_upper"
    if "push" in g:
        return "strength_push"
    if "pull" in g:
        return "strength_pull"
    return "strength_other"


def recent_strength(uid, start, end):
    """{datum: grupper} för styrkepass från start till end (inklusive), ur det du faktiskt gjort."""
    out = {}
    for a in db.q("SELECT id, date FROM activities WHERE user_id=? AND sport='strength' AND duplicate_of IS NULL AND date>=? AND date<=?",
                  (uid, start, end)):
        g = strength_groups(uid, a["id"]) - {"core"}
        out.setdefault(a["date"], set()).update(g)
    return out


SORE_WORDS = {"legs": ("ben", "lår", "vad", "säte", "rumpa", "hamstring"), "push": ("bröst", "triceps", "axl", "push"),
              "pull": ("rygg", "biceps", "pull", "lats"), "core": ("bål", "mage")}


def soreness_groups_of_note(n):
    txt = ((n["text"] or "") + " " + (n["body_part"] or "")).lower()
    if n["kind"] != "soreness" and "träningsv" not in txt:
        return []
    bp = (n["body_part"] or "").lower()
    return [g for g in GROUPS if bp == g] or [g for g, ws in SORE_WORDS.items() if any(w in txt for w in ws)]


def soreness(uid, on=None):
    """{grupp: sista dag} för aktiv träningsvärk. Från snabbvalet (kind soreness) eller en notering som nämner träningsvärk."""
    out = {}
    on = on or dt.date.today().isoformat()
    for n in active_notes(uid, on):
        until = n["active_until"] or "9999"
        if (n["ts"] or 0) > 1e9:          # värken toppar 1–3 dygn efter passet: räkna från rapporten, högst dagen efter
            until = min(until, (dt.date.fromtimestamp(n["ts"]) + dt.timedelta(days=1)).isoformat())
        if until < on:
            continue
        for g in soreness_groups_of_note(n):
            out[g] = max(out.get(g, ""), until)
    return out


def match_plan(uid, aid):
    a = db.one("SELECT * FROM activities WHERE id=?", (aid,))
    if db.one("SELECT 1 FROM plan_sessions WHERE activity_id=?", (aid,)):
        return
    s = db.one("SELECT id FROM plan_sessions WHERE user_id=? AND date=? AND sport=? AND status IN ('planned','missed') "
               "ORDER BY (hard=?) DESC, hard DESC LIMIT 1", (uid, a["date"], a["sport"], 1 if a["hard"] else 0))
    if s:
        db.run("UPDATE plan_sessions SET status='done', activity_id=? WHERE id=?", (aid, s["id"]))


def rematch(uid, since):
    """Kopplar redan synkade pass till planerade pass, t.ex. när planen byggts efter synken."""
    for a in db.q("SELECT id FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? ORDER BY start_utc", (uid, since)):
        match_plan(uid, a["id"])


def reclassify_all(uid):
    """Räknar om bedömningen av alla pass från sparad rådata. Körs vid start."""
    mhr = max_hr(uid)
    lthr = est_lthr(uid)
    gz = garmin_zones(uid)
    for a in db.q("SELECT id,sport,source,duration_s,avg_hr,raw,z1_s,z2_s,z3_s FROM activities WHERE user_id=?", (uid,)):
        try:
            raw = json.loads(a["raw"]) if a["raw"] else {}
        except ValueError:
            raw = {}
        if a["source"] == "garmin" and not raw.get("distance") and raw.get("duration") and abs(raw["duration"] - a["duration_s"]) > 60:
            db.run("UPDATE activities SET duration_s=? WHERE id=?", (raw["duration"], a["id"]))     # styrka: hela passets tid
            a["duration_s"] = raw["duration"]
        old = (a["z1_s"], a["z2_s"], a["z3_s"]) if (a["z1_s"] is not None and a["source"] == "fil") else None
        A = assess(a["sport"], a["duration_s"], a["avg_hr"], lthr, raw, old, gz["floors"] if gz else None)
        z = A["z"] or (None, None, None)
        db.run("UPDATE activities SET intensity=?,hard=?,structure=?,z1_s=?,z2_s=?,z3_s=?,load=? WHERE id=?",
               (A["intensity"], A["hard"], A["structure"], z[0], z[1], z[2],
                session_load(a["sport"], a["duration_s"], a["avg_hr"], mhr, A["z"]), a["id"]))


def acts(uid, days):
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    return db.q("SELECT * FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? ORDER BY start_utc",
                (uid, since))


def longest_run_km(uid, days=30, before=None):
    before = before or dt.date.today().isoformat()
    since = (dt.date.fromisoformat(before) - dt.timedelta(days=days)).isoformat()
    r = db.one("SELECT MAX(distance_m) m FROM activities WHERE user_id=? AND duplicate_of IS NULL AND sport='run' "
               "AND date>=? AND date<=?", (uid, since, before))
    return round(r["m"] / 1000.0, 1) if r and r["m"] else None


def patterns(uid, weeks=8):
    """Sammanfattar hur användaren faktiskt tränar. Styr dagval, volym och passlängd i schemat."""
    rows = [r for r in acts(uid, weeks * 7) if r["sport"] != "other"]     # golf, promenader och liknande räknas inte som träning
    out = {"weeks": weeks, "n": len(rows), "enough": len(rows) >= 6}
    if not rows:
        return out
    first = dt.date.fromisoformat(rows[0]["date"])
    span_weeks = max(1.0, min(weeks, ((dt.date.today() - first).days + 1) / 7.0))
    out["span_weeks"] = round(span_weeks, 1)
    out["hours_per_week"] = round(sum(r["duration_s"] for r in rows) / 3600 / span_weeks, 1)
    out["sessions_per_week"] = round(len(rows) / span_weeks, 1)
    by_sport = {}
    for sp in ("run", "ride", "strength", "other"):
        rs = [r for r in rows if r["sport"] == sp]
        if not rs:
            continue
        wd = [0] * 7
        for r in rs:
            wd[r["weekday"]] += 1
        by_sport[sp] = {
            "per_week": round(len(rs) / span_weeks, 1),
            "hours_per_week": round(sum(r["duration_s"] for r in rs) / 3600 / span_weeks, 1),
            "km_per_week": round(sum(r["distance_m"] or 0 for r in rs) / 1000 / span_weeks, 1),
            "median_min": round(statistics.median(r["duration_s"] for r in rs) / 60),
            "weekday_counts": wd,
            "weekday_pref": [round(c / max(wd), 2) if max(wd) else 0 for c in wd],
        }
    out["by_sport"] = by_sport
    wd_all = [0] * 7
    for r in rows:
        wd_all[r["weekday"]] += 1
    out["weekday_counts"] = wd_all
    out["usual_days"] = [i for i, c in enumerate(wd_all) if c >= 0.35 * span_weeks]
    out["rest_days"] = [i for i, c in enumerate(wd_all) if c <= 0.12 * span_weeks]
    hours = sorted(r["hour"] for r in rows)
    h = hours[len(hours) // 2]
    out["usual_time"] = "på morgonen" if h < 10 else "mitt på dagen" if h < 15 else "på kvällen"
    runs = [r for r in rows if r["sport"] == "run" and r["distance_m"]]
    if runs:
        top = sorted(runs, key=lambda r: -r["distance_m"])[:max(2, len(runs) // 4)]
        cnt = [0] * 7
        for r in top:
            cnt[r["weekday"]] += 1
        out["long_run_day"] = cnt.index(max(cnt))
        out["long_run_day_clear"] = len(top) >= 3 and max(cnt) >= 0.5 * len(top)
        out["longest_run_km"] = round(top[0]["distance_m"] / 1000, 1)
        paces = [r["duration_s"] / (r["distance_m"] / 1000) for r in runs if r["distance_m"] > 2000]
        easy = [r["duration_s"] / (r["distance_m"] / 1000) for r in runs
                if r["distance_m"] > 2000 and not r["hard"] and r["intensity"] in ("Z1", None)]
        if paces:
            out["median_pace_s"] = round(statistics.median(paces))
        if easy:
            out["easy_pace_s"] = round(statistics.median(easy))
    zs = [0.0, 0.0, 0.0]                 # tid i zoner när den finns, annars hela passet i sin zon
    for r in rows:
        if r["sport"] not in ("run", "ride"):
            continue
        if r["z1_s"] is not None:
            zs = [zs[0] + r["z1_s"], zs[1] + (r["z2_s"] or 0), zs[2] + (r["z3_s"] or 0)]
        elif r["intensity"] in ("Z1", "Z2", "Z3"):
            zs[int(r["intensity"][1]) - 1] += r["duration_s"]
    if sum(zs) > 0:
        out["zone_share"] = {"Z%d" % (i + 1): round(100 * zs[i] / sum(zs)) for i in range(3)}
    out["hard_per_week"] = round(sum(1 for r in rows if r["hard"]) / span_weeks, 1)
    # veckoserie för diagram
    series = []
    monday = dt.date.today() - dt.timedelta(days=dt.date.today().weekday())
    for i in range(weeks - 1, -1, -1):
        ws = monday - dt.timedelta(weeks=i)
        we = ws + dt.timedelta(days=6)
        wr = [r for r in rows if ws.isoformat() <= r["date"] <= we.isoformat()]
        series.append({"week_start": ws.isoformat(),
                       "hours": round(sum(r["duration_s"] for r in wr) / 3600, 1),
                       "run_km": round(sum(r["distance_m"] or 0 for r in wr if r["sport"] == "run") / 1000, 1),
                       "load": round(sum(r["load"] or 0 for r in wr)),
                       "by_sport": {sp: round(sum(r["duration_s"] for r in wr if r["sport"] == sp) / 3600, 1)
                                    for sp in ("run", "ride", "strength", "other")}})
    out["series"] = series
    return out


def health_trend(uid):
    """HRV: 7 dagars snitt mot 28 dagars baslinje. Sömn: snitt senaste 3 nätterna."""
    since = (dt.date.today() - dt.timedelta(days=35)).isoformat()
    rows = db.q("SELECT * FROM daily_health WHERE user_id=? AND date>=? ORDER BY date", (uid, since))
    out = {"days": len(rows)}
    hrv = [(r["date"], r["hrv_ms"]) for r in rows if r["hrv_ms"]]
    if len(hrv) >= 10:
        base = [v for _, v in hrv[:-7]] or [v for _, v in hrv]
        recent = [v for _, v in hrv[-7:]]
        b, rc = statistics.mean(base), statistics.mean(recent)
        sd = statistics.pstdev(base) if len(base) > 2 else 0
        out.update({"hrv_baseline": round(b), "hrv_recent": round(rc),
                    "hrv_low": rc < b - max(sd * 0.75, b * 0.07)})
    sl = [r["sleep_s"] for r in rows if r["sleep_s"]][-3:]
    if sl:
        out["sleep_h_3d"] = round(statistics.mean(sl) / 3600, 1)
        out["sleep_low"] = out["sleep_h_3d"] < 6.0
    rhr = [r["resting_hr"] for r in rows if r["resting_hr"]]
    if rhr:
        out["resting_hr"] = round(rhr[-1])
    return out


def active_notes(uid, on=None):
    on = on or dt.date.today().isoformat()
    return db.q("SELECT * FROM notes WHERE user_id=? AND (active_until IS NULL OR active_until>=?) ORDER BY ts DESC",
                (uid, on))


ILL_WORDS = ("sjuk", "förkyl", "feber", "halsont", "influensa", "covid", "magsjuk", "snor", "hosta")


def sick_days(uid, since, until):
    """Datum som täcks av en notering om sjukdom (förkylning, feber och liknande)."""
    out = set()
    for n in db.q("SELECT ts, text, active_until FROM notes WHERE user_id=? AND (active_until IS NULL OR active_until>=?)", (uid, since)):
        txt = (n["text"] or "").lower()
        if not any(w in txt for w in ILL_WORDS) or "inte längre sjuk" in txt or "symtomfri" in txt:
            continue
        d = max(dt.date.fromisoformat(since), dt.date.fromtimestamp(n["ts"] or 0))
        end = dt.date.fromisoformat(min(n["active_until"] or until, until))
        while d <= end:
            out.add(d.isoformat())
            d += dt.timedelta(days=1)
    return out


def compliance(uid, days=14):
    """Andel planerade pass som gjordes. Dagar du var sjuk räknas inte, och ett pass som gjordes en eller två dagar
    tidigare eller senare (samma träningsform) räknas som gjort."""
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    today = dt.date.today().isoformat()
    rows = db.q("SELECT id, date, sport, status FROM plan_sessions WHERE user_id=? AND date>=? AND date<? AND status IN ('done','missed')", (uid, since, today))
    sick = sick_days(uid, since, today)
    used = {r["activity_id"] for r in db.q("SELECT activity_id FROM plan_sessions WHERE user_id=? AND activity_id IS NOT NULL", (uid,))}
    free = db.q("SELECT id, date, sport FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=?", (uid, since))
    free = [a for a in free if a["id"] not in used]
    n = ok = 0
    for r in rows:
        if r["status"] == "missed" and r["date"] in sick:
            continue
        n += 1
        if r["status"] == "done":
            ok += 1
            continue
        d = dt.date.fromisoformat(r["date"])
        m = next((a for a in free if norm_sport(a["sport"]) == r["sport"] and abs((dt.date.fromisoformat(a["date"]) - d).days) <= 2), None)
        if m:
            free.remove(m)
            ok += 1
    if n < 4:
        return None
    return round(ok / n, 2)


def load_ratio(uid):
    """Senaste 7 dagarnas belastning delat med snittet för 42 dagar (per dag). None om historik saknas."""
    since = (dt.date.today() - dt.timedelta(days=42)).isoformat()
    rows = db.q("SELECT date, SUM(load) l FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? GROUP BY date", (uid, since))
    if len(rows) < 8:
        return None
    week = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    base = sum(r["l"] or 0 for r in rows) / 42.0
    recent = sum(r["l"] or 0 for r in rows if r["date"] > week) / 7.0
    return round(recent / base, 2) if base > 0 else None


def load_ratio_between(uid, start, end):
    """Belastning per dag mellan start och end, delat med snittet för de 42 dagarna före start."""
    s = dt.date.fromisoformat(start)
    base_from = (s - dt.timedelta(days=42)).isoformat()
    b = db.one("SELECT COALESCE(SUM(load),0) l, COUNT(DISTINCT date) n FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? AND date<?", (uid, base_from, start))
    r = db.one("SELECT COALESCE(SUM(load),0) l FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? AND date<=?", (uid, start, end))
    if not b or b["n"] < 8 or not b["l"]:
        return None
    days = (dt.date.fromisoformat(end) - s).days + 1
    return round((r["l"] / days) / (b["l"] / 42.0), 2)


def day_reliability(uid, days=42):
    """Andel planerade pass som blev gjorda, per veckodag. None för dagar med för lite underlag."""
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rows = db.q("SELECT date, status FROM plan_sessions WHERE user_id=? AND date>=? AND date<? AND status IN ('done','missed')",
                (uid, since, dt.date.today().isoformat()))
    out = []
    for wd in range(7):
        r = [x for x in rows if dt.date.fromisoformat(x["date"]).weekday() == wd]
        out.append(round(sum(1 for x in r if x["status"] == "done") / len(r), 2) if len(r) >= 3 else None)
    return out


def owed_key_session(uid, today=None):
    """Senast missade nyckelpass (intervaller, tröskel, test) inom 7 dagar som inte har ersatts av ett annat hårt löppass."""
    today = today or dt.date.today()
    rows = db.q("SELECT * FROM plan_sessions WHERE user_id=? AND status='missed' AND kind IN ('quality','test') AND date>=? AND date<? "
                "ORDER BY date DESC", (uid, (today - dt.timedelta(days=7)).isoformat(), today.isoformat()))
    for r in rows:
        try:
            orig = (json.loads(r["detail"] or "{}") or {}).get("carried_from") or r["date"]
        except ValueError:
            orig = r["date"]
        if (today - dt.date.fromisoformat(orig)).days > 10:
            continue
        comp = db.one("SELECT COUNT(*) n FROM activities a WHERE a.user_id=? AND a.duplicate_of IS NULL AND a.sport='run' AND a.hard=1 "
                      "AND a.date>=? AND a.date<=? AND a.id NOT IN (SELECT activity_id FROM plan_sessions WHERE activity_id IS NOT NULL "
                      "AND hard=1 AND kind IN ('quality','test','long','race'))", (uid, r["date"], today.isoformat()))
        if comp and comp["n"]:
            continue
        r["orig_date"] = orig
        return r
    return None


def fmt_pace(s):
    if not s:
        return None
    s = int(round(s))
    return "%d:%02d/km" % (s // 60, s % 60)
