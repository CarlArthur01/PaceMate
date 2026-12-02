"""Analys: dataserier till diagram, insikter i klartext, dagsläge och passdetaljer.

Allt räknas i kod från synkade pass och hälsovärden. Belastningsmåtten är beskrivande och används inte som skadeprognos.
"""
import datetime as dt
import json
import math
import statistics

from . import analysis, db, fitness, planner

WD = analysis.WEEKDAYS
TE_NAMES = {"RECOVERY": "Återhämtning", "AEROBIC_BASE": "Bas", "TEMPO": "Tempo", "LACTATE_THRESHOLD": "Tröskel", "VO2MAX": "VO2max",
            "ANAEROBIC_CAPACITY": "Anaerobt", "SPEED": "Fart", "SPRINT": "Sprint", "UNKNOWN": "Övrigt"}


def _raw(a):
    try:
        return json.loads(a["raw"]) if a.get("raw") else {}
    except ValueError:
        return {}


def _acts(uid, days):
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    return db.q("SELECT * FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? ORDER BY start_utc", (uid, since))


def _c(x, d=1):
    return ("%.*f" % (d, x)).replace(".", ",")


def _pace(s):
    s = int(round(s))
    return "%d:%02d" % (s // 60, s % 60)


def weeks(uid, n=16):
    today = dt.date.today()
    mon = planner.monday_of(today)
    rows = _acts(uid, n * 7 + 7)
    out = []
    for i in range(n - 1, -1, -1):
        ws = mon - dt.timedelta(weeks=i)
        we = (ws + dt.timedelta(days=6)).isoformat()
        wr = [r for r in rows if ws.isoformat() <= r["date"] <= we]
        runs = [r for r in wr if r["sport"] == "run"]
        z = [0.0, 0.0, 0.0]
        for r in wr:
            if r["sport"] in ("run", "ride"):
                if r["z1_s"] is not None:
                    z = [z[0] + r["z1_s"], z[1] + (r["z2_s"] or 0), z[2] + (r["z3_s"] or 0)]
                elif r["intensity"] in ("Z1", "Z2", "Z3"):
                    z[int(r["intensity"][1]) - 1] += r["duration_s"]
        out.append({"start": ws.isoformat(), "current": i == 0,
                    "hours": {sp: round(sum(r["duration_s"] for r in wr if r["sport"] == sp) / 3600.0, 2) for sp in ("run", "ride", "strength", "other")},
                    "run_km": round(sum(r["distance_m"] or 0 for r in runs) / 1000.0, 1),
                    "longest_km": round(max([r["distance_m"] or 0 for r in runs] or [0]) / 1000.0, 1),
                    "sessions": len(wr), "hard": sum(1 for r in wr if r["hard"]), "load": round(sum(r["load"] or 0 for r in wr)),
                    "zone_min": [round(v / 60.0) for v in z]})
    return out


def load_series(uid, days=120):
    """Dagsbelastning med två glidande medel: 42 dagar (grundform) och 7 dagar (aktuell belastning)."""
    today = dt.date.today()
    start = today - dt.timedelta(days=days + 60)
    daily = {}
    for r in db.q("SELECT date, SUM(load) l FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? GROUP BY date", (uid, start.isoformat())):
        daily[r["date"]] = r["l"] or 0
    ctl = atl = 0.0
    out = []
    d = start
    while d <= today:
        v = daily.get(d.isoformat(), 0)
        ctl += (v - ctl) / 42.0
        atl += (v - atl) / 7.0
        if (today - d).days <= days:
            out.append({"date": d.isoformat(), "load": round(v), "base": round(ctl, 1), "recent": round(atl, 1)})
        d += dt.timedelta(days=1)
    return out


def pred_series(uid, n=14):
    """Skattad tröskelfart och halvmaratontid vecka för vecka, från bästa 5 och 10 km de 10 veckorna före."""
    today = dt.date.today()
    runs = db.q("SELECT date, raw FROM activities WHERE user_id=? AND sport='run' AND duplicate_of IS NULL AND raw IS NOT NULL", (uid,))
    pts = []
    for a in runs:
        raw = _raw(a)
        for key, km in (("fastestSplit_5000", 5.0), ("fastestSplit_10000", 10.0)):
            t = raw.get(key)
            if t and 600 < t < 4 * 3600:
                pts.append((a["date"], fitness.t_pace_from(km, t)))
    out = []
    for i in range(n - 1, -1, -1):
        d = today - dt.timedelta(weeks=i)
        lo = (d - dt.timedelta(days=70)).isoformat()
        c = [p for dd, p in pts if lo <= dd <= d.isoformat()]
        if c:
            T = min(c)
            t5 = fitness.riegel(3600.0, 3600.0 / T, 5.0)
            out.append({"date": d.isoformat(), "t_pace": round(T, 1), "hm_s": round(fitness.riegel(t5, 5, 21.0975))})
    return out


def run_points(uid, days=120):
    """Ett värde per löppass: fart, puls, effektivitet och löpteknik."""
    out = []
    for a in _acts(uid, days):
        if a["sport"] != "run" or not a["distance_m"] or a["distance_m"] < 2000:
            continue
        raw = _raw(a)
        sp = a["distance_m"] / a["duration_s"]
        pt = {"id": a["id"], "date": a["date"], "name": a["name"], "km": round(a["distance_m"] / 1000.0, 1), "pace_s": round(1000.0 / sp),
              "hr": a["avg_hr"], "hard": a["hard"], "structure": a["structure"],
              "cadence": raw.get("averageRunningCadenceInStepsPerMinute"), "gct": raw.get("avgGroundContactTime"),
              "vr": raw.get("avgVerticalRatio"), "stride": raw.get("avgStrideLength"), "power": raw.get("avgPower"),
              "temp": raw.get("minTemperature"), "te": raw.get("aerobicTrainingEffect"), "label": raw.get("trainingEffectLabel")}
        if a["avg_hr"] and not a["hard"] and a["duration_s"] >= 1200:
            pt["ef"] = round(sp * 60.0 / a["avg_hr"], 3)          # meter per minut per pulsslag
        out.append(pt)
    return out


def health_series(uid, days=60):
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    rows = db.q("SELECT date,hrv_ms,sleep_s,resting_hr,stress FROM daily_health WHERE user_id=? AND date>=? ORDER BY date", (uid, since))
    for r in rows:
        r["sleep_h"] = round(r["sleep_s"] / 3600.0, 2) if r["sleep_s"] else None
    return rows


def heat(uid, days=84):
    """Antal pass per veckodag och tid på dygnet."""
    slots = [(5, 9, "05–09"), (9, 12, "09–12"), (12, 15, "12–15"), (15, 18, "15–18"), (18, 21, "18–21"), (21, 29, "21–05")]
    grid = [[0] * 7 for _ in slots]
    for a in _acts(uid, days):
        h = a["hour"] if a["hour"] >= 5 else a["hour"] + 24
        for i, (lo, hi, _) in enumerate(slots):
            if lo <= h < hi:
                grid[i][a["weekday"]] += 1
    return {"rows": [s[2] for s in slots], "cols": [w[:3] for w in WD], "grid": grid}


def bests(uid):
    out = []
    since = (dt.date.today() - dt.timedelta(days=70)).isoformat()
    runs = db.q("SELECT date, raw FROM activities WHERE user_id=? AND sport='run' AND duplicate_of IS NULL AND raw IS NOT NULL", (uid,))
    for key, label, km in (("fastestSplit_1000", "1 km", 1.0), ("fastestSplit_1609", "1 mile", 1.609), ("fastestSplit_5000", "5 km", 5.0), ("fastestSplit_10000", "10 km", 10.0)):
        allb = recent = None
        for a in runs:
            t = _raw(a).get(key)
            if not t or t <= 0:
                continue
            if allb is None or t < allb[0]:
                allb = (t, a["date"])
            if a["date"] >= since and (recent is None or t < recent[0]):
                recent = (t, a["date"])
        if allb:
            out.append({"dist": label, "time": fitness.clock(allb[0]), "pace": _pace(allb[0] / km), "date": allb[1],
                        "recent": fitness.clock(recent[0]) if recent else None, "recent_date": recent[1] if recent else None})
    return out


def te_mix(uid, days=56):
    cnt = {}
    for a in _acts(uid, days):
        if a["sport"] not in ("run", "ride"):
            continue
        lab = str(_raw(a).get("trainingEffectLabel") or "UNKNOWN").upper()
        cnt[lab] = cnt.get(lab, 0) + 1
    order = ["RECOVERY", "AEROBIC_BASE", "TEMPO", "LACTATE_THRESHOLD", "VO2MAX", "ANAEROBIC_CAPACITY", "SPEED", "SPRINT", "UNKNOWN"]
    return [{"name": TE_NAMES.get(k, k), "n": cnt[k]} for k in order if cnt.get(k)]


def readiness(uid):
    """Dagsläge i tre nivåer med skälen utskrivna. Ingen poäng med falsk precision."""
    today = dt.date.today()
    h = analysis.health_trend(uid)
    why, level = [], 2
    last = db.one("SELECT hrv_ms, sleep_s, date FROM daily_health WHERE user_id=? AND date>=? ORDER BY date DESC LIMIT 1",
                  (uid, (today - dt.timedelta(days=1)).isoformat()))
    if h.get("hrv_baseline"):
        if h.get("hrv_low"):
            level = min(level, 1)
            why.append({"t": "warn", "s": "HRV %s ms, under din baslinje på %s" % (h["hrv_recent"], h["hrv_baseline"])})
        else:
            why.append({"t": "good", "s": "HRV %s ms, i nivå med din baslinje (%s)" % (h["hrv_recent"], h["hrv_baseline"])})
    if last and last["sleep_s"]:
        sh = last["sleep_s"] / 3600.0
        if sh < 6:
            level = min(level, 1)
            why.append({"t": "warn", "s": "%s h sömn i natt" % _c(sh)})
        else:
            why.append({"t": "good", "s": "%s h sömn i natt" % _c(sh)})
    y = db.one("SELECT MAX(hard) h, SUM(duration_s) d FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date=?",
               (uid, (today - dt.timedelta(days=1)).isoformat()))
    if y and y["h"]:
        level = min(level, 1)
        why.append({"t": "info", "s": "Hårt pass i går: i dag passar lugnt eller styrka för överkroppen"})
    t = db.one("SELECT MAX(hard) h FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date=?", (uid, today.isoformat()))
    if t and t["h"]:
        why.append({"t": "info", "s": "Du har redan gjort ett hårt pass i dag"})
    inj = [n for n in analysis.active_notes(uid) if n["kind"] == "injury" and (n["severity"] or 0) >= 2]
    if inj:
        level = 0 if max(n["severity"] for n in inj) >= 3 else min(level, 1)
        why.append({"t": "warn", "s": "Känning: %s" % (inj[0]["body_part"] or inj[0]["text"])})
    if not why:
        why.append({"t": "info", "s": "Inga hälsovärden synkade ännu. Bedömningen bygger bara på dina pass."})
    return {"level": level, "label": ["Vila eller alternativ träning", "Håll det lugnt i dag", "Redo för veckans pass"][level], "why": why}


def cards(uid):
    """Insikter i klartext, viktigast först."""
    out = []
    W = weeks(uid, 12)
    done = [w for w in W if not w["current"]]
    last4, prev4 = done[-4:], done[-8:-4]
    pat = analysis.patterns(uid)
    A = fitness.anchors(uid)
    goal = planner.primary_goal(uid, dt.date.today())
    pts = run_points(uid, 120)

    def add(tone, title, body, value=None, prio=5):
        out.append({"tone": tone, "title": title, "body": body, "value": value, "prio": prio})

    # intensitetsfördelning
    zm = [sum(w["zone_min"][i] for w in last4) for i in range(3)]
    if sum(zm) >= 120:
        sh = [round(100.0 * v / sum(zm)) for v in zm]
        if sh[1] >= 25:
            add("warn", "För mycket i mellanzonen", "%d %% av din konditionstid de senaste fyra veckorna låg i tempo- och tröskelzonen och bara %d %% var lugn. "
                "Lugna pass som går för fort ger trötthet utan att bygga mer. Håll distanspassen under puls %s så orkar du trycka på i de hårda."
                % (sh[1], sh[0], (A["zones"][1]["hi"] + 1) if A.get("zones") else "zon 2"), "%d %%" % sh[1], 1)
        elif sh[0] >= 75:
            add("good", "Bra balans mellan lugnt och hårt", "%d %% lugnt, %d %% tröskel och %d %% hårt de senaste fyra veckorna. Det är den fördelning som håller över tid." % tuple(sh), "%d %%" % sh[0], 6)
    # volymtrend
    if len(last4) == 4 and len(prev4) == 4:
        h1, h0 = sum(sum(w["hours"].values()) for w in last4) / 4.0, sum(sum(w["hours"].values()) for w in prev4) / 4.0
        k1, k0 = sum(w["run_km"] for w in last4) / 4.0, sum(w["run_km"] for w in prev4) / 4.0
        if k0 > 5:
            ch = (k1 / k0 - 1) * 100
            add("good" if 0 < ch <= 30 else "warn" if ch > 30 or ch < -25 else "info", "Löpvolym",
                "%s km per vecka de senaste fyra veckorna mot %s km de fyra före (%s%d %%). %s" % (
                    _c(k1), _c(k0), "+" if ch >= 0 else "", round(ch),
                    "Snabb ökning: håll långpasset inom 10 %-regeln." if ch > 30 else "Stadig ökning." if ch > 3 else
                    "Volymen har sjunkit. Schemat bygger upp den igen stegvis." if ch < -10 else "Jämn nivå."), "%s km/v" % _c(k1), 3)
        if h0 > 0.5:
            add("info", "Träningstid", "%s timmar per vecka i snitt senaste fyra veckorna, %s de fyra före. Ditt mål är %s." % (_c(h1), _c(h0), _c(db.profile(uid)["hours_per_week"])), "%s h/v" % _c(h1), 7)
    # kontinuitet
    streak = 0
    for w in reversed(done):
        if w["sessions"] >= 3:
            streak += 1
        else:
            break
    lastact = db.one("SELECT MAX(date) d FROM activities WHERE user_id=? AND duplicate_of IS NULL", (uid,))
    if streak >= 3:
        add("good", "Kontinuitet", "%d veckor i rad med minst tre pass. Jämn träning över tid slår enstaka toppveckor." % streak, "%d v" % streak, 6)
    elif lastact and lastact["d"] and (dt.date.today() - dt.date.fromisoformat(lastact["d"])).days >= 5:
        add("warn", "Uppehåll", "%d dagar sedan senaste passet. Första passet tillbaka hålls lugnt." % (dt.date.today() - dt.date.fromisoformat(lastact["d"])).days, None, 2)
    # form och mål
    P = pred_series(uid, 14)
    if len(P) >= 2:
        first, cur = P[0], P[-1]
        d = first["hm_s"] - cur["hm_s"]
        if abs(d) >= 30:
            add("good" if d > 0 else "info", "Formkurva", "Din skattade halvmaratontid har gått från %s till %s på %d veckor. Skattningen bygger på dina snabbaste 5 och 10 km i träning."
                % (fitness.clock(first["hm_s"]), fitness.clock(cur["hm_s"]), len(P) - 1), fitness.clock(cur["hm_s"]), 2)
    if goal and A.get("t_pace") and goal.get("distance_km"):
        pred = fitness.riegel(3600.0, 3600.0 / A["t_pace"], goal["distance_km"])
        days = (dt.date.fromisoformat(goal["date"]) - dt.date.today()).days
        if goal.get("target_time_s"):
            gap = (pred / goal["target_time_s"] - 1) * 100
            add("good" if gap <= 0 else "info" if gap < 6 else "warn", "Avstånd till målet",
                "Måltid %s på %s. Formen pekar mot %s i dag, alltså %s. %d veckor kvar." % (
                    fitness.clock(goal["target_time_s"]), goal["title"], fitness.clock(pred),
                    "du är redan där" if gap <= 0 else "%s %% kvar att hämta" % _c(gap), days // 7), fitness.clock(pred), 1)
        else:
            add("info", "Prognos för %s" % goal["title"], "Formen pekar mot %s i dag (%s/km). %d veckor kvar. Lägg in en måltid under Mål så räknas loppfartspassen mot den."
                % (fitness.clock(pred), _pace(pred / goal["distance_km"]), days // 7), fitness.clock(pred), 2)
        lr = analysis.longest_run_km(uid, 30)
        if lr:
            add("info", "Långpasset mot loppdistansen", "Ditt längsta pass senaste 30 dagarna är %s km, %d %% av loppets %s km. Schemat ökar högst 10 %% åt gången." % (
                _c(lr), round(100 * lr / goal["distance_km"]), _c(goal["distance_km"])), "%s km" % _c(lr), 4)
    # aerob effektivitet
    ef = [(p["date"], p["ef"]) for p in pts if p.get("ef")]
    cut = (dt.date.today() - dt.timedelta(days=28)).isoformat()
    new, old = [v for d, v in ef if d >= cut], [v for d, v in ef if d < cut]
    if len(new) >= 3 and len(old) >= 3:
        ch = (statistics.median(new) / statistics.median(old) - 1) * 100
        add("good" if ch > 1.5 else "info" if ch > -2 else "warn", "Aerob effektivitet",
            "Fart per pulsslag på lugna pass har ändrats %s%s %% de senaste fyra veckorna jämfört med innan. %s" % (
                "+" if ch >= 0 else "", _c(ch), "Du springer fortare på samma puls: grundkonditionen växer." if ch > 1.5 else
                "Oförändrat. Det tar 4–8 veckor av jämn träning innan det syns." if ch > -2 else
                "Lägre än tidigare. Vanliga orsaker är trötthet, kyla, backigare rundor eller för lite lugn volym."), "%s%s %%" % ("+" if ch >= 0 else "", _c(ch)), 3)
    # hårda pass rygg i rygg
    hard_days = sorted(set(r["date"] for r in _acts(uid, 28) if r["hard"]))
    b2b = sum(1 for a, b in zip(hard_days, hard_days[1:]) if (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days == 1)
    if b2b:
        add("warn", "Hårda pass två dagar i rad", "Det har hänt %d gånger de senaste fyra veckorna. Kvaliteten i det andra passet blir lidande och återhämtningen tar längre tid. Schemat lägger alltid minst en lugn dag emellan." % b2b, "%d ggr" % b2b, 2)
    elif len(hard_days) >= 3:
        add("good", "Bra avstånd mellan hårda pass", "%d hårda pass på fyra veckor, alltid med minst en lugn dag emellan." % len(hard_days), None, 8)
    # styrka
    st = [r for r in _acts(uid, 28) if r["sport"] == "strength"]
    if st:
        sets = [(_raw(r).get("totalSets") or 0) for r in st]
        add("good" if len(st) >= 6 else "info", "Styrka", "%d styrkepass på fyra veckor (%s per vecka), i snitt %d min%s. För löpekonomin ger två pass i veckan med tunga benövningar mest."
            % (len(st), _c(len(st) / 4.0), round(statistics.mean(r["duration_s"] for r in st) / 60), (" och %d set" % round(statistics.mean(sets))) if any(sets) else ""), "%s/v" % _c(len(st) / 4.0), 5)
    else:
        add("warn", "Ingen styrka senaste fyra veckorna", "Tung benstyrka två gånger i veckan förbättrar löpekonomin och gör benen tåligare. Schemat lägger in det stegvis.", None, 3)
    # löpteknik
    cad = [p["cadence"] for p in pts if p.get("cadence") and not p["hard"]]
    if len(cad) >= 5:
        m = statistics.median(cad)
        add("info", "Stegfrekvens", "Median %d steg per minut på lugna pass%s. %s" % (
            round(m), (", markkontakt %d ms" % round(statistics.median([p["gct"] for p in pts if p.get("gct")]))) if any(p.get("gct") for p in pts) else "",
            "Det är lågt. Prova 5 % högre frekvens med kortare steg på ett par lugna pass: det minskar stöten i knä och höft utan att kosta mer energi när du vant dig."
            if m < 160 else "Det ligger inom det vanliga för distanslöpare."), "%d spm" % round(m), 6 if m < 160 else 9)
    # återhämtning
    h = analysis.health_trend(uid)
    if h.get("hrv_baseline"):
        add("warn" if h.get("hrv_low") else "good", "HRV", "Senaste sju nätterna %s ms mot baslinjen %s ms. %s" % (
            h["hrv_recent"], h["hrv_baseline"], "Under din normala nivå: veckan får högst ett hårt pass." if h.get("hrv_low") else "Kroppen tar emot träningen som den ska."), "%s ms" % h["hrv_recent"], 2 if h.get("hrv_low") else 7)
    sl = [r["sleep_h"] for r in health_series(uid, 14) if r["sleep_h"]]
    if len(sl) >= 5:
        short = sum(1 for v in sl if v < 6.5)
        add("warn" if statistics.mean(sl) < 6.5 else "good" if statistics.mean(sl) >= 7 else "info", "Sömn",
            "%s timmar i snitt senaste %d nätterna, %d nätter under 6,5 timmar. Sömnen är där träningen omvandlas till form." % (_c(statistics.mean(sl)), len(sl), short), "%s h" % _c(statistics.mean(sl)), 5)
    # belastning
    L = load_series(uid, 30)
    if L and L[-1]["base"] > 5:
        r = L[-1]["recent"] / L[-1]["base"]
        add("info", "Belastning just nu", "Senaste sju dagarna ligger på %d %% av din sexveckorsnivå. %s" % (
            round(r * 100), "Du tränar klart mer än du brukar: lägg in en lugn dag." if r > 1.4 else "Lättare period: bra läge för ett nyckelpass." if r < 0.75 else "I nivå med vad kroppen är van vid."), "%d %%" % round(r * 100), 4 if r > 1.4 else 8)
    # mönster
    if pat.get("enough"):
        ud = pat.get("usual_days", [])
        add("info", "När du tränar", "%s, vanligen %s. %s" % (
            "Utspritt över alla veckodagar" if len(ud) >= 6 else ("Oftast " + ", ".join(WD[d] for d in ud)) if ud else "Utan fasta dagar", pat.get("usual_time", ""),
            ("Vilar oftast %s." % ", ".join(WD[d] for d in pat["rest_days"])) if pat.get("rest_days") else "Ingen fast vilodag."), None, 9)
    if A.get("confidence") != "hög" and A.get("t_pace"):
        add("info", "Skarpare farter med ett test", "Farter och zoner är skattade från träningspass (säkerhet: %s). Ett 30-minuterstest eller ett färskt lopp ger mätta värden." % A["confidence"], None, 4)
    out.sort(key=lambda c: c["prio"])
    return out


def analysis_payload(uid):
    A = fitness.anchors(uid)
    goal = planner.primary_goal(uid, dt.date.today())
    P = A.get("paces") or {}
    names = [("recovery", "Återhämtning", 1), ("easy", "Lugn distans", 2), ("steady", "Maratonansträngning", 3), ("hm", "Halvmarafart", 3),
             ("threshold", "Tröskel", 4), ("10k", "10 km-fart", 4), ("vo2", "Intervaller 2–5 min", 5), ("strides", "Stegringslopp", 5)]
    return {"weeks": weeks(uid, 16), "load": load_series(uid, 120), "pred": pred_series(uid, 14), "runs": run_points(uid, 120),
            "health": health_series(uid, 60), "heat": heat(uid), "bests": bests(uid), "te": te_mix(uid), "cards": cards(uid),
            "fitness": {"t_pace": fitness.fmt(A["t_pace"]) if A.get("t_pace") else None, "t_source": A.get("t_source"), "confidence": A.get("confidence"),
                        "lthr": A.get("lthr"), "lthr_source": A.get("lthr_source"), "zones": A.get("zones"), "notes": A.get("notes"),
                        "hrmax": A.get("hrmax"), "hrmax_observed": A.get("hrmax_observed"), "watch_zones": A.get("watch_zones"), "watch_method": A.get("watch_method"),
                        "paces": [{"name": n, "z": z, "pace": fitness.rng(P[k])} for k, n, z in names if k in P],
                        "pred": [{"name": k, "time": fitness.clock(v)} for k, v in (A.get("pred") or {}).items()]},
            "goal": dict(goal, target=fitness.clock(goal["target_time_s"]) if goal.get("target_time_s") else None) if goal else None,
            "longest_30d": analysis.longest_run_km(uid), "patterns": {k: analysis.patterns(uid).get(k) for k in ("hours_per_week", "sessions_per_week", "easy_pace_s", "hard_per_week", "enough", "n")}}


def session_view(uid, s):
    """Planerat pass med tolkad detalj och senaste loggade vikter."""
    s = dict(s)
    try:
        s["detail"] = json.loads(s["detail"]) if s.get("detail") else None
    except ValueError:
        s["detail"] = None
    if s["detail"] and s["detail"].get("exercises"):
        for e in s["detail"]["exercises"]:
            last = db.one("SELECT weight, reps, date FROM exercise_log WHERE user_id=? AND exercise=? AND session_id!=? ORDER BY date DESC, id DESC LIMIT 1",
                          (uid, e["id"], s["id"]))
            now = db.one("SELECT weight, reps FROM exercise_log WHERE user_id=? AND exercise=? AND session_id=? ORDER BY id DESC LIMIT 1", (uid, e["id"], s["id"]))
            e["last"], e["logged"] = last, now
    return s


def today_payload(uid):
    today = dt.date.today()
    wk = planner.get_week(uid, planner.monday_of(today))
    day = next(d for d in wk["days"] if d["date"] == today.isoformat())
    sess = [session_view(uid, s) for s in day["sessions"]]
    nxt = db.q("SELECT * FROM plan_sessions WHERE user_id=? AND date>? AND status='planned' ORDER BY date, hard DESC LIMIT 3", (uid, today.isoformat()))
    allw = [s for d in wk["days"] for s in d["sessions"]]
    acts = [a for d in wk["days"] for a in d["activities"]]
    goal = planner.primary_goal(uid, today)
    A = fitness.anchors(uid)
    W = weeks(uid, 8)
    return {"date": today.isoformat(), "weekday": WD[today.weekday()], "weather": day["weather"], "sessions": sess, "activities": day["activities"],
            "next": [session_view(uid, s) for s in nxt], "readiness": readiness(uid),
            "week": {"summary": wk["summary"], "planned": len([s for s in allw if s["status"] not in ("skipped", "moved")]), "done": len([s for s in allw if s["status"] == "done"]),
                     "hours_done": round(sum(a["duration_s"] for a in acts if a["sport"] != "other") / 3600.0, 1),
                     "hours_plan": (wk["summary"] or {}).get("hours_target"), "run_km_done": round(sum(a["distance_m"] or 0 for a in acts if a["sport"] == "run") / 1000.0, 1),
                     "run_km_plan": (wk["summary"] or {}).get("run_km_target"),
                     "days": [{"date": d["date"], "wd": d["weekday"][:3], "sessions": [{"id": s["id"], "title": s["title"], "sport": s["sport"], "status": s["status"], "intensity": s["intensity"],
                                                                                         "min": s["duration_min"]} for s in d["sessions"]],
                               "acts": len(d["activities"])} for d in wk["days"]]},
            "goal": dict(goal, days=(dt.date.fromisoformat(goal["date"]) - today).days,
                         pred=fitness.clock(fitness.riegel(3600.0, 3600.0 / A["t_pace"], goal["distance_km"])) if A.get("t_pace") and goal.get("distance_km") else None,
                         target=fitness.clock(goal["target_time_s"]) if goal.get("target_time_s") else None) if goal else None,
            "cards": cards(uid)[:4], "weeks": W, "fitness": {"t_pace": fitness.fmt(A["t_pace"]) if A.get("t_pace") else None, "lthr": A.get("lthr"), "confidence": A.get("confidence")},
            "health": health_series(uid, 14), "has_data": bool(db.one("SELECT 1 FROM activities WHERE user_id=? LIMIT 1", (uid,)))}


def activity_view(uid, aid):
    a = db.one("SELECT * FROM activities WHERE id=? AND user_id=?", (aid, uid))
    if not a:
        return None
    raw = _raw(a)
    out = {k: a[k] for k in ("id", "date", "sport", "name", "duration_s", "distance_m", "avg_hr", "max_hr", "elev_m", "avg_power", "hard", "structure", "load", "source", "hour")}
    out["zones5"] = [round((raw.get("hrTimeInZone_%d" % i) or 0) / 60.0, 1) for i in range(1, 6)] if raw.get("hrTimeInZone_1") is not None else None
    out["zones3"] = [round((a[k] or 0) / 60.0, 1) for k in ("z1_s", "z2_s", "z3_s")] if a["z1_s"] is not None else None
    m = []

    def put(label, val, unit="", d=0):
        if val is not None and val != 0:
            m.append({"k": label, "v": _c(val, d) + unit})
    if a["sport"] == "run" and a["distance_m"]:
        m.append({"k": "Fart", "v": _pace(a["duration_s"] / (a["distance_m"] / 1000.0)) + "/km"})
        if raw.get("avgGradeAdjustedSpeed"):
            m.append({"k": "Lutningsjusterad fart", "v": _pace(1000.0 / raw["avgGradeAdjustedSpeed"]) + "/km"})
    if a["sport"] == "ride" and a["distance_m"]:
        put("Snittfart", a["distance_m"] / a["duration_s"] * 3.6, " km/h", 1)
    put("Snittpuls", a["avg_hr"]); put("Maxpuls", a["max_hr"]); put("Höjdmeter", a["elev_m"], " m")
    put("Stegfrekvens", raw.get("averageRunningCadenceInStepsPerMinute"), " spm"); put("Steglängd", (raw.get("avgStrideLength") or 0) / 100.0, " m", 2)
    put("Markkontakt", raw.get("avgGroundContactTime"), " ms"); put("Vertikal kvot", raw.get("avgVerticalRatio"), " %", 1)
    put("Snitteffekt", raw.get("avgPower") or a["avg_power"], " W"); put("Aerob träningseffekt", raw.get("aerobicTrainingEffect"), "", 1)
    put("Anaerob träningseffekt", raw.get("anaerobicTrainingEffect"), "", 1); put("Kalorier", raw.get("calories"), " kcal")
    put("Set", raw.get("totalSets")); put("Repetitioner", raw.get("totalReps"))
    if raw.get("minTemperature") is not None and a["sport"] != "strength":
        m.append({"k": "Temperatur", "v": "%d °C" % round(raw["minTemperature"])})
    for key, lab in (("fastestSplit_1000", "Snabbaste 1 km"), ("fastestSplit_5000", "Snabbaste 5 km"), ("fastestSplit_10000", "Snabbaste 10 km")):
        if raw.get(key):
            m.append({"k": lab, "v": fitness.clock(raw[key])})
    out["metrics"] = m
    out["label"] = TE_NAMES.get(str(raw.get("trainingEffectLabel") or "").upper())
    notes = []
    if a["sport"] == "run" and a["distance_m"]:
        A = fitness.anchors(uid)
        lr = db.one("SELECT MAX(distance_m) m FROM activities WHERE user_id=? AND sport='run' AND duplicate_of IS NULL AND date<? AND date>=?",
                    (uid, a["date"], (dt.date.fromisoformat(a["date"]) - dt.timedelta(days=30)).isoformat()))
        if lr and lr["m"] and a["distance_m"] > lr["m"] * 1.1:
            notes.append("Passet var %d %% längre än ditt längsta de 30 dagarna innan. Över 10 %% hänger ihop med högre skaderisk: ta det lugnt ett par dagar." % round((a["distance_m"] / lr["m"] - 1) * 100))
        if out["zones3"] and not a["hard"] and out["zones3"][1] + out["zones3"][2] >= 5 and A.get("zones"):
            notes.append("%d min över zon 3 trots att passet inte var ett kvalitetspass. Håll distanspass under puls %d." % (round(out["zones3"][1] + out["zones3"][2]), A["zones"][1]["hi"] + 1))
        if a["hard"]:
            notes.append("Räknas som hårt pass (%s) utifrån tid i höga zoner, inte snittpuls." % (a["structure"] or "hårt"))
    plan = db.one("SELECT id, title, kind, duration_min, distance_km, detail FROM plan_sessions WHERE activity_id=?", (aid,))
    if plan:
        try:
            det = json.loads(plan.pop("detail") or "null") or {}
        except Exception:
            det = {}
        plan["blocks"] = det.get("blocks") or []
        if det.get("exercises"):                    # styrka: planerade övningar och vikterna du loggade på passet
            plan["exercises"] = []
            for e in det["exercises"]:
                lg = db.one("SELECT weight, reps FROM exercise_log WHERE user_id=? AND exercise=? AND session_id=? ORDER BY id DESC LIMIT 1", (uid, e["id"], plan["id"]))
                plan["exercises"].append({"name": e.get("name"), "sets": e.get("sets"), "reps": e.get("reps"), "logged": lg})
        out["plan"] = plan
        if plan["kind"] == "test":
            keys = ("dur_s", "dist_m", "pace_s", "lthr", "t_pace", "approx", "start_s", "end_s", "pace_first10", "pace_last10", "hr_first10", "hr_last5", "date")
            tt = db.get(uid, "threshold_test") or {}
            res = tt if tt.get("activity_id") == aid else fitness.test_from_streams(uid, aid)
            if res:
                out["test"] = {k: res.get(k) for k in keys}
                prev = db.one("SELECT a.id FROM plan_sessions ps JOIN activities a ON a.id=ps.activity_id WHERE ps.user_id=? AND ps.kind='test' "
                              "AND ps.status='done' AND a.date<? ORDER BY a.date DESC LIMIT 1", (uid, a["date"]))
                p = fitness.test_from_streams(uid, prev["id"]) if prev else None
                out["test"]["prev"] = {k: p.get(k) for k in ("date", "pace_s", "lthr", "t_pace", "dist_m", "dur_s")} if p else None
    out["notes"] = notes
    return out
