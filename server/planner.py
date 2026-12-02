"""Regelmotor som bygger veckoschemat. Reglerna kommer från docs/traningsvetenskap.md.

Schemat anpassas efter: mål och fas, användarens faktiska mönster (dagar, volym, passlängd),
längsta löppass senaste 30 dagarna (110 %-spärren), väder, HRV/sömn, känningar och hur mycket
av förra veckornas plan som blev gjord.
"""
import datetime as dt
import json
import re
import time

from . import analysis, db, fitness, sessions, weather

WD = analysis.WEEKDAYS
UPPER = ("axel", "arm", "hand", "nacke", "armbåge", "finger", "bröst")
PHASE_NAMES = {"grund": "Grundträning", "uppbyggnad": "Uppbyggnad", "specifik": "Loppspecifik",
               "formtoppning": "Formtoppning", "tavling": "Tävlingsvecka", "allman": "Allmän träning"}


def monday_of(d):
    return d - dt.timedelta(days=d.weekday())


def primary_goal(uid, on):
    return db.one("SELECT * FROM goals WHERE user_id=? AND status='active' AND date>=? "
                  "ORDER BY is_primary DESC, date LIMIT 1", (uid, on.isoformat()))


def phase_for(goal, week_start):
    """Returnerar (fas, veckor till tävlingsveckan, avlastningsvecka?)."""
    if not goal:
        return "allman", None, week_start.isocalendar()[1] % 4 == 0
    race = dt.date.fromisoformat(goal["date"])
    wtr = (monday_of(race) - week_start).days // 7
    dist = goal.get("distance_km") or 21.1
    taper = 1 if dist <= 10.5 else 2 if dist <= 25 else 3     # veckor inklusive tävlingsveckan, högst 21 dagar
    if wtr <= 0:
        return "tavling", 0, False
    if wtr < taper:
        return "formtoppning", wtr, False
    if wtr < taper + 5:
        ph = "specifik"
    elif wtr < taper + 14:
        ph = "uppbyggnad"
    else:
        ph = "grund"
    return ph, wtr, wtr % 4 == 3


def phase_step(uid, phase, week_start):
    """Antal tidigare veckor i samma fas (avlastningsveckor räknas inte). Styr stegringen av passen."""
    n = 0
    for w in db.q("SELECT summary FROM plan_weeks WHERE user_id=? AND phase=? AND week_start<?", (uid, phase, week_start.isoformat())):
        try:
            if not json.loads(w["summary"]).get("deload"):
                n += 1
        except ValueError:
            pass
    return n


def build_week(uid, week_start, today=None, replan=False):
    today = today or dt.date.today()
    p = db.profile(uid)
    pat = analysis.patterns(uid)
    goal = primary_goal(uid, week_start)
    health = analysis.health_trend(uid)
    notes = analysis.active_notes(uid, week_start.isoformat())
    comp = analysis.compliance(uid)
    mhr = analysis.max_hr(uid)
    wx = weather.week_conditions(p, week_start)
    phase, wtr, deload = phase_for(goal, week_start)
    reasons = []
    by = pat.get("by_sport", {})
    A = fitness.anchors(uid, today)
    step = phase_step(uid, phase, week_start)
    ez = (A.get("paces") or {}).get("easy")
    easy_pace = (ez[0] + ez[1]) / 2.0 if ez else (pat.get("easy_pace_s") or pat.get("median_pace_s") or 380)
    if A.get("t_pace"):
        reasons.append("Farterna utgår från %s: tröskelfart %s/km%s. Säkerhet: %s." % (
            A["t_source"], fitness.fmt(A["t_pace"]),
            (", vilket pekar mot %s på halvmaraton" % fitness.clock(A["pred"]["Halvmaraton"])) if A.get("pred") else "", A["confidence"]))
    zs = pat.get("zone_share")
    if zs and zs.get("Z2", 0) >= 30:
        cap = fitness.hr(A, 1, 2)
        reasons.append("%d %% av din konditionstid ligger i mellanzonen (tempo). Dina lugna pass går för fort för att vara lugna%s. "
                       "Schemat håller dem lugnare så att de hårda passen kan bli riktigt hårda: det ger mer för samma tid."
                       % (zs["Z2"], (", håll pulsen %s" % cap) if cap else ""))

    # --- tidsbudget: från faktisk nivå, stegvis upp mot målet ---
    ahead = max(0, (week_start - monday_of(today)).days // 7)        # veckor framåt: prognos som räknas om varje vecka
    H_goal = float(p.get("hours_per_week") or 6)
    H = H_goal
    if pat.get("enough") and pat["hours_per_week"] < H_goal * 0.85:
        H = min(H_goal, pat["hours_per_week"] + 1.0 + 0.5 * ahead)
        reasons.append("Du har tränat %.1f h/vecka senaste tiden (golf och promenader oräknat). Veckotiden ökar stegvis mot ditt mål på %.1f h, den här veckan %.1f h."
                       % (pat["hours_per_week"], H_goal, H))
    if comp is not None and comp < 0.6 and ahead <= 1:
        H *= 0.9
        reasons.append("Du har genomfört %d %% av planerade pass senaste två veckorna, så veckan är något lättare." % round(comp * 100))

    # --- löpvolym: ca 6-8 % per vecka från faktisk nivå, upp till vad veckotiden rymmer ---
    base_km = by.get("run", {}).get("km_per_week") if pat.get("enough") and by.get("run") else None
    if not base_km:
        base_km = float(p.get("weekly_run_km") or 20)
    peak_km = min(60.0, max(base_km, 0.58 * H_goal * 3600 / easy_pace))
    base_km = min(peak_km, base_km * 1.06 ** (ahead * 0.75))
    mult = {"tavling": 0.45, "formtoppning": 0.70}.get(phase, 0.80 if deload else 1.08)
    week_km = min(peak_km * (1.0 if mult >= 1 else mult), base_km * mult)
    if ahead >= 2:
        reasons.append("Det här är en prognos. Volym, farter och pass räknas om varje vecka utifrån vad du faktiskt har gjort.")
    if deload:
        H *= 0.78
        reasons.append("Avlastningsvecka: ungefär en femtedel mindre volym så att kroppen hinner ta upp träningen.")
    if phase == "formtoppning":
        H *= 0.75
        reasons.append("Formtoppning: volymen kapas, farten behålls.")
    if phase == "tavling":
        H *= 0.55

    # --- känningar, HRV, sömn ---
    inj = [n for n in notes if n["kind"] == "injury" and (n["severity"] or 0) >= 1]
    leg_inj = [n for n in inj if not any(u in (n["body_part"] or "").lower() for u in UPPER)]
    up_inj = [n for n in inj if n not in leg_inj]
    sev = max([n["severity"] or 0 for n in leg_inj] or [0])
    n_quality = {"allman": 1, "grund": 1, "uppbyggnad": 2, "specifik": 2, "formtoppning": 1, "tavling": 1}[phase]
    if H < 6 or deload:
        n_quality = min(n_quality, 1)
    if health.get("hrv_low"):
        n_quality = min(n_quality, 1)
        reasons.append("Din HRV ligger under din baslinje (%s mot %s ms), så veckan har högst ett hårt pass."
                       % (health["hrv_recent"], health["hrv_baseline"]))
    if health.get("sleep_low"):
        n_quality = min(n_quality, 1)
        reasons.append("Kort sömn senaste nätterna (%.1f h i snitt): ett hårt pass mindre." % health["sleep_h_3d"])
    if sev >= 2:
        n_quality = 0
        week_km *= 0.7 if sev == 2 else 0
        part = leg_inj[0]["body_part"] or "benen"
        reasons.append(("Känning i %s: inga hårda löppass och kortare löpning tills det känns bra." % part) if sev == 2 else
                       ("Tydlig smärta i %s: ingen löpning den här veckan. Håller det i sig mer än några dagar bör en fysioterapeut titta på det." % part))
    elif sev == 1:
        reasons.append("Lätt känning i %s noterad: avbryt hårda pass om det förvärras." % (leg_inj[0]["body_part"] or "benen"))

    # --- 110 %-spärren ---
    l30 = analysis.longest_run_km(uid, 30, today.isoformat())
    cap = round(l30 * 1.10 ** (1 + ahead * 0.75), 1) if l30 else None      # framåt: spärren växer högst 10 % per vecka
    long_max = {"allman": 14, "grund": 16, "uppbyggnad": 18, "specifik": 20, "formtoppning": 14, "tavling": 0}[phase]
    if goal and goal.get("distance_km"):
        long_max = min(long_max, max(8, goal["distance_km"] * 1.0))
    long_km = min(long_max, week_km * (0.50 if phase in ("uppbyggnad", "specifik") else 0.42))
    if deload:
        long_km *= 0.85
    if cap and long_km > cap:
        long_km = cap
        if ahead == 0:
            reasons.append("Långpasset stannar på %.1f km: högst 10 %% längre än ditt längsta pass senaste 30 dagarna (%.1f km)." % (cap, l30))
    elif not l30 and sev < 3:
        reasons.append("Ingen löphistorik är synkad ännu: passlängderna bygger på veckovolymen du angett (%g km)." % base_km)

    # --- bygg passlistan ---
    S = []
    race_wd = None
    goal_pace = None
    if goal and goal.get("distance_km") and A.get("t_pace"):
        pred = fitness.riegel(3600.0, 3600.0 / A["t_pace"], goal["distance_km"])
        if goal.get("target_time_s"):
            gp, pp = goal["target_time_s"] / goal["distance_km"], pred / goal["distance_km"]
            if gp < pp * 0.96:
                goal_pace = pp
                reasons.append("Måltiden %s kräver %s/km. Formen just nu pekar mot %s (%s/km), alltså %d %% kvar att hämta. Loppfartspassen utgår från nuvarande form och skruvas upp när nya resultat visar att du är där."
                               % (fitness.clock(goal["target_time_s"]), fitness.fmt(gp), fitness.clock(pred), fitness.fmt(pp), round((pp / gp - 1) * 100)))
            else:
                goal_pace = gp
    elif goal and goal.get("target_time_s") and goal.get("distance_km"):
        goal_pace = goal["target_time_s"] / goal["distance_km"]
    if phase == "tavling" and goal:
        race_wd = dt.date.fromisoformat(goal["date"]).weekday()
        r = sessions.race(goal, A)
        r["fixed_day"] = race_wd
        S.append(r)
    run_n = int(round(by.get("run", {}).get("per_week", 3))) if pat.get("enough") and by.get("run") else 3
    run_n = max(3 if sev < 2 else 2, min(5, run_n))
    if sev >= 3:
        run_n = 0
    if base_km < 40 and n_quality > 1:
        n_quality = 1
        reasons.append("Vid %d km löpning i veckan ger ett kvalitetspass plus långpass bäst utbyte, och resten lugnt. Ett andra kvalitetspass läggs till när volymen passerat 40 km." % round(base_km))
    used_km = 0.0
    if run_n and phase != "tavling" and long_km >= 5:
        variant = "lugn"
        if not deload and sev == 0 and step % 2 == 1:
            variant = {"uppbyggnad": "progressiv", "specifik": "loppfart" if long_km >= 13 else "progressiv"}.get(phase, "lugn")
        S.append(sessions.long_run(A, long_km, variant))
        used_km += long_km
    Q = []
    if run_n and n_quality:
        max_work = int(min(40, 20 + base_km * 0.5))
        if phase in ("grund", "allman"):
            Q.append(sessions.threshold(A, min(step // 2, 2), min(max_work, 32)) if (step % 2 == 0 or deload) else sessions.hills(A, step // 2))
        elif phase == "uppbyggnad":
            if n_quality >= 2:
                Q += [sessions.threshold(A, step, max_work), sessions.vo2(A, step)]
            else:
                Q.append(sessions.vo2(A, step // 3 + 1) if step % 3 == 2 else sessions.threshold(A, step - step // 3, max_work))
        elif phase == "specifik":
            # varannan vecka ligger loppfarten i långpasset: då blir veckans kvalitetspass tröskel
            lp = any(x["title"] == "Långpass med loppfart" for x in S)
            Q.append(sessions.threshold(A, 2, max_work) if lp else sessions.race_pace(A, step // 2, goal_pace))
            if n_quality >= 2 and not lp:
                Q.append(sessions.threshold(A, 2, max_work))
        elif phase == "formtoppning":
            Q.append(sessions.race_pace(A, 0, goal_pace, short=True))
        else:
            Q.append(sessions.opener(A, goal_pace))
        if deload and phase not in ("formtoppning", "tavling"):
            Q = [sessions.threshold(A, 0, 24)]
        if (A["confidence"] != "hög" and A.get("t_pace") and phase in ("grund", "allman", "uppbyggnad") and not deload
                and sev == 0 and not health.get("hrv_low") and ahead <= 1 and A["confidence"] != "hög"
                and not db.one("SELECT 1 FROM plan_sessions WHERE user_id=? AND kind='test' AND status IN ('planned','done') AND date>=? AND date<?",
                               (uid, (week_start - dt.timedelta(days=56)).isoformat(), week_start.isoformat()))):
            Q[0] = sessions.test30(A)
            reasons.append("Veckans hårda pass är ett 30-minuterstest. Det ger mätt tröskelfart och tröskelpuls, och alla farter och zoner räknas om från det.")
    for s in Q[:n_quality]:
        if cap and s["distance_km"] and s["distance_km"] > cap:
            alt = [sessions.race_pace(A, 0, goal_pace, short=True), sessions.threshold(A, 0, 24)] if phase in ("specifik", "formtoppning") else [sessions.threshold(A, 0, 24)]
            s = next((x for x in alt if x["distance_km"] <= cap), None)
            if not s:
                continue
        S.append(s)
        used_km += s["distance_km"] or 0
    n_easy = max(0, run_n - sum(1 for s in S if s["sport"] == "run" and s["kind"] != "race"))
    if phase == "tavling":
        n_easy = min(n_easy, 2)
    rest_km = max(0.0, week_km - used_km)
    if n_easy and rest_km >= 3:
        each = max(4.0, min(12.0, rest_km / n_easy))
        if cap:
            each = min(each, cap)
        for i in range(n_easy):
            S.append(sessions.easy(A, each, strides=(i == 0 and sev == 0), recovery=(i == 1 and n_easy >= 3)))
    # Benstyrka: tung styrka förbättrar löpekonomin (Blagrove m.fl. 2018). Forskningen: 2 pass/vecka under uppbyggnad,
    # 1 underhållspass nära loppet. Eget val i profilen går före. Ingen tung benstyrka loppveckan.
    legs_n = p.get("legs_per_week")
    if legs_n is None:
        legs_n = 1 if phase in ("specifik", "formtoppning") else 2
    legs_n = 0 if phase == "tavling" else max(0, min(3, int(legs_n)))
    upper_n = max(0, min(3, int(p.get("upper_per_week") or 0)))
    upper_txt = (up_inj[0]["body_part"] if up_inj else None)
    smin = max(30, min(60, by.get("strength", {}).get("median_min", 50)))
    for _ in range(legs_n):
        S.append(sessions.strength("strength_legs" if sev < 2 else "strength_upper", phase, step, bool(p.get("has_gym")), upper_txt, minutes=smin))
    if sev >= 2 and legs_n:
        reasons.append("Benstyrkan är utbytt mot överkropp och bål tills känningen släppt.")
    # Överkropp för att det är kul: på lugna dagar, utöver veckans tid, så de tar ingen plats från löpningen.
    for _ in range(upper_n if phase != "tavling" else 0):          # loppveckan: ingen styrka alls
        u = sessions.strength("strength_upper", phase, step, bool(p.get("has_gym")), upper_txt, minutes=smin)
        u["extra"] = True
        S.append(u)

    # --- cykling eller annan kondition på resterande tid ---
    used_h = sum(s["duration_min"] for s in S if not s.get("extra")) / 60.0
    left = H - used_h
    rides = (by.get("ride") or p.get("has_bike")) and phase != "tavling"
    if sev >= 3:
        left = max(left, 2.0)
    if left >= 0.7 and (rides or sev >= 3):
        ok_days = [i for i in range(7) if wx[i]["ride_ok"]]
        n_x = 2 if ((left >= 2.2 and ok_days and p.get("has_bike")) or sev >= 3) else 1
        for _ in range(n_x):
            dur = int(min(left / n_x * 60, 120, max(45, by.get("ride", {}).get("median_min", 75))))
            if ok_days and p.get("has_bike"):
                r = sessions.ride(A, dur)
                r["ok_days"] = ok_days
                S.append(r)
            elif p.get("has_trainer"):
                S.append(sessions.ride(A, min(dur, 75), indoor=True))
            elif p.get("has_gym"):
                why = next((w["ride_why"] for w in wx if w["ride_why"]), "vädret tillåter inte cykling ute")
                S.append(sessions.cross(A, min(dur, 45)))
                r = "Cykling ute är utbytt mot kondition inne: %s." % why
                if r not in reasons:
                    reasons.append(r)
    # trimma om veckan blev för lång
    total = sum(s["duration_min"] for s in S if not s.get("extra")) / 60.0
    while total > H * 1.12:
        cand = [s for s in S if s["kind"] in ("cross", "ride", "easy")]
        if not cand:
            break
        S.remove(cand[-1])
        total = sum(s["duration_min"] for s in S if not s.get("extra")) / 60.0

    # --- vilka dagar är lediga, vad är redan gjort ---
    n_full = len(S)
    start_i = 0
    done = []
    if replan and week_start <= today <= week_start + dt.timedelta(days=6):
        start_i = today.weekday()
        db.run("UPDATE plan_sessions SET status='missed' WHERE user_id=? AND status='planned' AND date<?", (uid, today.isoformat()))
        wk_end = (week_start + dt.timedelta(days=6)).isoformat()
        analysis.rematch(uid, week_start.isoformat())
        done = db.q("SELECT ps.date, ps.sport, ps.kind, ps.hard, a.hard AS a_hard, ps.activity_id AS aid FROM plan_sessions ps "
                    "LEFT JOIN activities a ON a.id=ps.activity_id WHERE ps.user_id=? AND ps.date>=? AND ps.date<=? AND ps.status='done'",
                    (uid, week_start.isoformat(), wk_end))
        for d in done:      # det som faktiskt gjordes avgör: ett lugnt pass som blev intervaller räknas som hårt
            if d["a_hard"] and not d["hard"]:
                d["hard"], d["kind"] = 1, "quality"
            if d["sport"] == "strength" and d.get("aid"):      # vad som faktiskt tränades, enligt klockans övningsdata
                d["kind"] = analysis.strength_kind(uid, d["aid"], d["kind"])
        extra = db.q("SELECT * FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? AND date<=? "
                     "AND id NOT IN (SELECT activity_id FROM plan_sessions WHERE activity_id IS NOT NULL)",
                     (uid, week_start.isoformat(), today.isoformat()))
        for a in extra:
            k = "long" if a["sport"] == "run" and (a["distance_m"] or 0) >= max(long_km, 8) * 900 and not a["hard"] else \
                "quality" if a["hard"] else analysis.strength_kind(uid, a["id"]) if a["sport"] == "strength" else "easy"
            done.append({"date": a["date"], "sport": a["sport"], "kind": k, "hard": 1 if k in ("long", "quality") else 0})
    # pass som användaren eller coachen har flyttat ligger kvar, strukna pass läggs inte tillbaka
    first_day = (week_start + dt.timedelta(days=start_i)).isoformat()
    last_day = (week_start + dt.timedelta(days=6)).isoformat()
    pinned = db.q("SELECT * FROM plan_sessions WHERE user_id=? AND date>=? AND date<=? AND status='planned' AND pinned=1",
                  (uid, first_day, last_day))
    skipped = db.q("SELECT * FROM plan_sessions WHERE user_id=? AND date>=? AND date<=? AND status='skipped'",
                   (uid, week_start.isoformat(), last_day))
    for d in list(done) + pinned + skipped:   # ta bort motsvarande pass ur veckans lista
        # Styrka byts aldrig mellan ben och överkropp: ett överkroppspass ersätter inte benpasset.
        m = next((s for s in S if s["sport"] == d["sport"] and s["kind"] == d["kind"]), None) or \
            (None if d["sport"] == "strength" else
             next((s for s in S if s["sport"] == d["sport"] and s["kind"] != "race" and bool(s["hard"]) == bool(d["hard"])), None))
        if m:
            S.remove(m)
    done = list(done) + pinned
    avail = [d for d in p.get("available_days", list(range(7))) if d >= start_i]

    # --- önskemål från dig via coachen: ett visst pass en viss dag, eller vila ---
    reqs = [r for r in (db.get(uid, "plan_requests", []) or []) if first_day <= r.get("date", "") <= last_day]
    rest_req = {(dt.date.fromisoformat(r["date"]) - week_start).days for r in reqs if r.get("kind") == "rest"}
    for r in reqs:
        if r.get("kind") == "rest":
            continue
        i = (dt.date.fromisoformat(r["date"]) - week_start).days
        m = next((s for s in S if s["kind"] == r["kind"] and s.get("fixed_day") is None), None)
        if not m:
            if r["kind"] in ("strength_legs", "strength_upper"):
                m = sessions.strength(r["kind"], phase, step, bool(p.get("has_gym")), upper_txt,
                                      minutes=max(30, min(60, by.get("strength", {}).get("median_min", 50))))
            elif r["kind"] == "easy":
                m = sessions.easy(A, 6.0)
            elif r["kind"] == "cross":
                m = sessions.cross(A, 40)
            if m:
                S.append(m)
        if m:
            m["fixed_day"] = i
            m["reason_extra"] = "Inlagt på din begäran."

    # --- missade nyckelpass flyttas till bästa lediga dag i stället för att försvinna ---
    carried = None
    if start_i or week_start == monday_of(today):
        ow = analysis.owed_key_session(uid, today)
        q_i = next((i for i, s in enumerate(S) if s["kind"] in ("quality", "test")), None)
        if ow and q_i is not None:
            try:
                det = json.loads(ow["detail"]) if ow.get("detail") else None
            except ValueError:
                det = None
            det = dict(det or {}, carried_from=ow["orig_date"])
            carried = {"sport": ow["sport"], "kind": ow["kind"], "title": ow["title"], "description": ow["description"],
                       "duration_min": ow["duration_min"], "distance_km": ow["distance_km"], "intensity": ow["intensity"],
                       "hard": 1, "detail": det, "carried_id": ow["id"],
                       "reason_extra": "Flyttat från %s %s, då passet missades." % (WD[dt.date.fromisoformat(ow["date"]).weekday()], ow["date"][8:].lstrip("0") + "/" + ow["date"][5:7].lstrip("0"))}
            S[q_i] = carried
        elif ow and q_i is None:
            reasons.append("Ett missat %s tas inte igen den här veckan eftersom veckan inte har plats för ett hårt pass (%s)." % (
                ow["title"].lower(), "känning" if sev >= 2 else "låg HRV eller kort sömn" if (health.get("hrv_low") or health.get("sleep_low")) else "avlastning eller formtoppning"))

    # --- beteende: dagar där du ofta missar pass får inte nyckelpassen ---
    rel = analysis.day_reliability(uid)
    weak_days = [i for i, r in enumerate(rel) if r is not None and r < 0.5]
    if weak_days:
        reasons.append("Du missar ofta pass på %s, så nyckelpassen läggs helst andra dagar." % " och ".join(WD[d] for d in weak_days))

    days = [{"s": [], "hard": False, "heavy": False, "long": False} for _ in range(7)]
    # Dagar där du eller coachen strukit ett pass, eller bett om vila, blir vilodagar. Inget nytt läggs där.
    for i in rest_req | {(dt.date.fromisoformat(x["date"]) - week_start).days for x in skipped if x["date"] >= first_day}:
        if 0 <= i < 7:
            days[i]["s"] = [None, None]
            days[i]["rest"] = True
    # Pass som redan låg i schemat behåller sin dag om inget talar emot det, så att planen inte hoppar runt i onödan.
    keep = {((dt.date.fromisoformat(x["date"]) - week_start).days, x["kind"]) for x in db.q(
        "SELECT date, kind FROM plan_sessions WHERE user_id=? AND date>=? AND date<=? AND status='planned' AND pinned=0",
        (uid, first_day, last_day))}
    for d in done:
        i = (dt.date.fromisoformat(d["date"]) - week_start).days
        if 0 <= i < 7:
            days[i]["hard"] |= bool(d["hard"])
            days[i]["heavy"] |= d["kind"] == "strength_legs"
            days[i]["long"] |= d["kind"] == "long"
            days[i]["strength"] = days[i].get("strength") or d["sport"] == "strength"
            days[i]["easy"] = days[i].get("easy") or (d["sport"] != "strength" and not d["hard"])
            days[i]["s"].append(None)
    yday = (week_start - dt.timedelta(days=1)).isoformat()
    prev = db.one("SELECT MAX(hard) h FROM plan_sessions WHERE user_id=? AND date=? AND status IN ('planned','done')", (uid, yday))
    preva = db.one("SELECT MAX(hard) h FROM activities WHERE user_id=? AND date=? AND duplicate_of IS NULL", (uid, yday))
    prev_hard = bool((prev and prev["h"]) or (preva and preva["h"]))

    lr_day = p.get("long_run_day")
    if lr_day is None:
        lr_day = pat.get("long_run_day") if pat.get("long_run_day_clear") else 6

    rest_days = pat.get("rest_days", []) if pat.get("enough") else []
    treadmill = bool(p.get("has_treadmill", p.get("has_gym")))

    def pref(s, d):
        if s["kind"] == "long":
            return 2.0 if d == lr_day else 0.6 if d in (5, 6) else 0.0
        w = by.get(s["sport"], {}).get("weekday_pref")
        return w[d] if w else 0.3

    def score(s, d):
        if s.get("fixed_day") is not None:
            return 100 if d == s["fixed_day"] else -1e9
        if d not in avail:
            return -1e9
        day = days[d]
        n = len(day["s"])
        if s.get("extra"):         # överkropp för att det är kul: lugna dagar, gärna samma dag som en lugn löptur
            if day.get("rest") or n >= 2 or day.get("strength") or any(x is not None and x["sport"] == "strength" for x in day["s"]):
                return -1e9
            sc = 0.5
            if day["hard"] or day["long"]:
                sc -= 6
            if day.get("easy") or any(x is not None and not x["hard"] and x["sport"] != "strength" for x in day["s"]):
                sc += 1.5
            if any(x is not None and x.get("extra") for i in (d - 1, d + 1) if 0 <= i < 7 for x in days[i]["s"]):
                sc -= 1.0
            if (d, s["kind"]) in keep:
                sc += 2.5
            return sc
        sc = pref(s, d)
        if n >= 2:
            return -1e9
        if n == 1:
            o = day["s"][0]
            if o is None or (s["sport"] == "strength") == (o["sport"] == "strength"):
                return -1e9
            if o["kind"] in ("long", "race") or s["kind"] in ("long", "race"):
                return -1e9
            sc -= 2.5
        pd = days[d - 1] if d > 0 else {"hard": prev_hard, "heavy": False, "long": False}
        nd = days[d + 1] if d < 6 else {"hard": False, "heavy": False, "long": False}
        if s["hard"]:
            if pd["hard"] or nd["hard"]:
                sc -= 8
            if pd["heavy"]:
                sc -= 8
        if s["kind"] == "strength_legs":
            if nd["hard"]:
                sc -= 8
            if pd["long"]:
                sc -= 1.5
            if day["hard"]:
                sc += 2.0      # hårt löppass och tung benstyrka samma dag håller de lugna dagarna lugna
        if s["sport"] == "ride" and "ok_days" in s and d not in s["ok_days"]:
            return -1e9
        if s["sport"] == "ride" and wx[d]["tmax"] is not None:
            sc += min(1.0, max(0.0, wx[d]["tmax"] / 20.0))
        if s["sport"] == "run":
            bad = (not wx[d]["run_ok"]) or wx[d]["icy"]
            if bad and treadmill:
                sc -= 1.5 if s["kind"] == "long" else 0.2       # löpbandet tar intervaller och distans, långpass helst ute
            elif not wx[d]["run_ok"]:
                sc -= 4
            elif wx[d]["icy"] and s["hard"]:
                sc -= 1.5
        if d in weak_days:
            sc -= 2.5 if s["hard"] else 1.0
        if race_wd is not None and s["kind"] != "race":
            if d > race_wd:
                return -1e9
            if d == race_wd - 1:
                sc -= 6
        if not s["hard"] and s["sport"] != "strength" and n == 0 and (pd["hard"] or nd["hard"]):
            sc += 0.3
        if d in rest_days:
            sc -= 1.5          # användarens vanliga vilodagar lämnas helst fria, men styr inte
        if s["sport"] == "run" and not s["hard"]:      # sprid löpdagarna: hellre mitt i veckan än rygg i rygg med långpasset
            runs = [i for i in range(7) if i != d and (days[i]["hard"] or any(x and x["sport"] == "run" for x in days[i]["s"]))]
            if runs:
                sc += 0.4 * min(3, min(abs(i - d) for i in runs))
        if s["hard"]:          # sprid de hårda passen över veckan
            others = [i for i in range(7) if days[i]["hard"] and i != d]
            if others:
                dist = min(abs(i - d) for i in others)
                sc += 0.25 * min(3, dist) - 0.1 * max(0, dist - 4)
        if (d, s["kind"]) in keep:
            sc += 2.5
        return sc

    order = {"race": 0, "long": 1, "quality": 2, "test": 2, "strength_legs": 3, "strength_upper": 4, "easy": 5, "ride": 6, "cross": 7}
    S.sort(key=lambda s: (1 if s.get("extra") else 0, order[s["kind"]]))
    placed, dropped = [], []
    max_place = 99
    KEY = ("race", "long", "quality", "test")
    if start_i:        # mitt i veckan: missade lugna pass tas inte igen, nyckelpassen flyttas
        max_place = int(-(-n_full * len(avail) // 7))
        reasons.append("Resten av veckan planeras om varje dag utifrån vad du har gjort. Missade lugna pass stryks, missade nyckelpass flyttas till bästa lediga dag.")
    for s in S:
        best = max(range(7), key=lambda d: score(s, d))
        sc = score(s, best)
        if s["kind"] not in KEY and not s.get("extra") and len([x for x in placed if x["kind"] not in KEY and not x.get("extra")]) >= max(0, max_place - len([x for x in S if x["kind"] in KEY])):
            continue
        if sc < -3.5 and s["kind"] == "long" and sev < 3:
            s = sessions.easy(A, max(4.0, round(s["distance_km"] * 0.6, 1)))
            s["reason_extra"] = "Ersätter långpasset, som hade hamnat intill ett hårt pass."
            best = max(range(7), key=lambda d: score(s, d))
            sc = score(s, best)
        if sc < -50 or (sc < -3.5 and s["kind"] != "race"):
            dropped.append(s)
            continue
        day = days[best]
        day["s"].append(s)
        day["hard"] |= bool(s["hard"])
        day["heavy"] |= s["kind"] == "strength_legs"
        day["long"] |= s["kind"] == "long"
        s["day"] = best
        w = wx[best]
        why = []
        if len(day["s"]) == 2:
            why.append("Två pass samma dag: löpningen först och minst 6 timmar till styrkan om det går.")
        if s["sport"] == "run" and ((not w["run_ok"]) or w["icy"]) and s["kind"] != "race":
            cause = w["run_why"] if not w["run_ok"] else "risk för halka"
            if treadmill and s["kind"] != "long":
                s["indoor"] = True
                why.append("Löpband på gymmet: %s ute. Ställ bandet på 1 %% lutning, det motsvarar löpning ute. Samma fart och puls som i passet%s." % (
                    cause, ", och ställ in intervallfarten några sekunder innan varje intervall börjar" if s["hard"] else ""))
            elif treadmill:
                why.append("Prognosen visar %s. Spring på plogade vägar, eller dela passet: hälften ute och hälften på löpbandet." % cause)
            else:
                why.append("Prognosen visar %s: välj plogat underlag." % cause)
        if s.get("extra"):
            why.append("Överkropp för att det är kul, lagt på en lugn dag. Lätt för benen och räknas utöver veckans konditionstid.")
        if s.get("reason_extra"):
            why.insert(0, s["reason_extra"])
        s["reason"] = " ".join(why)
        placed.append(s)
    # --- vilodagar: antalet styrs av belastning och återhämtning, inte av en fast regel ---
    ratio = analysis.load_ratio(uid)
    tired = []
    if ratio is not None and ratio > 1.3:
        tired.append("senaste veckans belastning är %d %% av din normala nivå" % round(ratio * 100))
    if health.get("hrv_low"):
        tired.append("HRV under baslinjen")
    if health.get("sleep_low"):
        tired.append("kort sömn")
    if sev >= 2:
        tired.append("känning")
    if deload:
        tired.append("avlastningsvecka")
    target_rest = 2 if tired else 1
    if phase == "tavling":
        target_rest = 2
    past_rest = 0
    for i in range(start_i):
        di = (week_start + dt.timedelta(days=i)).isoformat()
        if not db.one("SELECT 1 FROM activities WHERE user_id=? AND date=? AND duplicate_of IS NULL AND sport!='other'", (uid, di)):
            past_rest += 1
    empty = [i for i in range(start_i, 7) if i in avail and not days[i]["s"] and not (race_wd is not None and i >= race_wd - 1)]
    extra_n = max(0, min(2, past_rest + len(empty) - target_rest))
    if comp is not None and comp < 0.6:
        extra_n = 0
    # Återhämtningspass bara om veckans tid annars inte nås, och aldrig dagen före ett hårt pass.
    done_h = (db.one("SELECT COALESCE(SUM(duration_s),0) s FROM activities WHERE user_id=? AND duplicate_of IS NULL AND date>=? AND date<?",
                     (uid, week_start.isoformat(), first_day))["s"] or 0) / 3600.0
    plan_h = done_h + sum((x.get("duration_min") or 0) for x in placed if not x.get("extra")) / 60.0
    if plan_h >= H * 0.9:
        extra_n = 0
    empty = [i for i in empty if not (i < 6 and days[i + 1]["hard"])]
    extra_n = min(extra_n, len(empty))
    if extra_n and phase != "tavling":
        def fill_score(i):
            pd = days[i - 1]["hard"] if i > 0 else prev_hard
            return (0 if i in rest_days else 2) + (0 if i in weak_days else 1) + (1.5 if pd else 0) + (0.5 if wx[i]["run_ok"] else 0)
        for i in sorted(empty, key=fill_score, reverse=True)[:extra_n]:
            pd = days[i - 1]["hard"] if i > 0 else prev_hard
            rp = (A.get("paces") or {}).get("recovery")
            if sev >= 2 or pd or not run_n:
                x = sessions.cross(A, 30)
                x["title"] = "Återhämtning: cykel eller crosstrainer"
            else:
                x = sessions.easy(A, round(27 * 60 / ((rp[0] + rp[1]) / 2.0), 1) if rp else 4.0, recovery=True)
            x["day"] = i
            x["reason"] = "Kort återhämtningspass i stället för en extra vilodag. Stryk det om kroppen säger nej, schemat räknar inte det som missat nyckelpass."
            if x["sport"] == "run" and ((not wx[i]["run_ok"]) or wx[i]["icy"]) and treadmill:
                x["indoor"] = True
            days[i]["s"].append(x)
            placed.append(x)
    rest_left = past_rest + len([i for i in range(start_i, 7) if not days[i]["s"] or days[i].get("rest")])
    reasons.append("Vilodagar den här veckan: %d. %s" % (
        rest_left, "Tävlingsvecka: extra vila så att benen är pigga på loppdagen." if phase == "tavling" else
        ("Minst två vilodagar eftersom %s." % ", ".join(tired)) if tired else
        "En vilodag räcker: belastningen ligger i nivå med vad du är van vid%s. Lediga dagar utöver den får ett kort återhämtningspass bara om veckans tid annars inte nås, och aldrig dagen före ett hårt pass." % (
            (" (%d %% av din normala nivå)" % round(ratio * 100)) if ratio else "")))
    hard_done = [d for d in done if d.get("hard") and d.get("date", "") <= today.isoformat() and "id" not in d]
    if hard_done:
        reasons.append("Du har redan gjort %d hårt pass den här veckan (senast %s). Det räknas in, så inget nytt hårt pass läggs dagen efter."
                       % (len(hard_done), max(d["date"] for d in hard_done)[5:]))
    if dropped:
        reasons.append("%d pass fick inte plats utan att krocka med återhämtningen och har strukits: %s."
                       % (len(dropped), ", ".join(sorted(set(s["title"].lower() for s in dropped)))))
    if pat.get("enough"):
        ud = pat.get("usual_days") or []
        if ud and len(ud) < 6:
            reasons.append("Dagarna följer ditt mönster: du tränar oftast %s." % ", ".join(WD[d] for d in ud))
        elif ud:
            reasons.append("Du tränar utspritt över hela veckan, så passen är lagda efter återhämtning: hårt, lugnt, hårt.")
    else:
        reasons.append("För lite historik för att läsa av ditt mönster ännu. Schemat bygger på dina inställningar och blir mer personligt när pass synkats.")

    # --- spara ---
    first = (week_start + dt.timedelta(days=start_i)).isoformat()
    last = (week_start + dt.timedelta(days=6)).isoformat()
    db.run("DELETE FROM plan_sessions WHERE user_id=? AND date>=? AND date<=? AND status IN ('planned','missed') AND pinned=0",
           (uid, first, last))
    for s in placed:
        if s.get("indoor") and s.get("detail") is not None:
            s["detail"] = dict(s["detail"], where="Löpband")
        if s.get("carried_id"):
            nd = (week_start + dt.timedelta(days=s["day"])).isoformat()
            db.run("UPDATE plan_sessions SET status='moved', reason=? WHERE id=?",
                   ("Flyttat till %s %s." % (WD[s["day"]], nd[8:].lstrip("0") + "/" + nd[5:7].lstrip("0")), s["carried_id"]))
        db.run("INSERT INTO plan_sessions(user_id,date,sport,kind,title,description,duration_min,distance_km,intensity,hard,reason,detail,pinned) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (uid, (week_start + dt.timedelta(days=s["day"])).isoformat(), s["sport"], s["kind"], s["title"],
                s["description"], s["duration_min"], s.get("distance_km"), s["intensity"], s["hard"], s.get("reason", ""),
                json.dumps(s["detail"], ensure_ascii=False) if s.get("detail") else None, 1 if s.get("carried_id") else 0))
    reasons = [re.sub(r"(\d)\.(\d)", r"\1,\2", r) for r in reasons]      # svenskt decimalkomma
    analysis.rematch(uid, week_start.isoformat())
    summary = {"built_on": today.isoformat(), "rest_target": target_rest, "load_ratio": ratio, "phase": phase, "phase_name": PHASE_NAMES[phase], "weeks_to_race": wtr, "deload": deload,
               "reasons": reasons, "hours_target": round(H, 1), "run_km_target": round(week_km, 1),
               "longest_30d_km": l30, "goal": goal["title"] if goal else None, "ahead": ahead}
    db.run("INSERT INTO plan_weeks(user_id,week_start,phase,summary,generated) VALUES(?,?,?,?,?) "
           "ON CONFLICT(user_id,week_start) DO UPDATE SET phase=excluded.phase,summary=excluded.summary,generated=excluded.generated",
           (uid, week_start.isoformat(), phase, json.dumps(summary), time.time()))
    return summary


def fmt_time(s):
    if not s:
        return ""
    s = int(s)
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)


def get_week(uid, week_start, create=True):
    today = dt.date.today()
    db.run("UPDATE plan_sessions SET status='missed' WHERE user_id=? AND status='planned' AND date<?", (uid, today.isoformat()))
    w = db.one("SELECT * FROM plan_weeks WHERE user_id=? AND week_start=?", (uid, week_start.isoformat()))
    current = week_start == monday_of(today)
    stale = False
    if w and current and create:
        try:
            stale = json.loads(w["summary"]).get("built_on") != today.isoformat()
        except ValueError:
            stale = True
    if (not w or stale) and create and week_start >= monday_of(today):
        build_week(uid, week_start, today, replan=current)
        if current:
            clear_future(uid)          # kommande veckor byggs om med det som hänt i dag
        w = db.one("SELECT * FROM plan_weeks WHERE user_id=? AND week_start=?", (uid, week_start.isoformat()))
    p = db.profile(uid)
    wx = weather.week_conditions(p, week_start)
    last = week_start + dt.timedelta(days=6)
    sess = db.q("SELECT * FROM plan_sessions WHERE user_id=? AND date>=? AND date<=? ORDER BY date, hard DESC, id",
                (uid, week_start.isoformat(), last.isoformat()))
    acts = db.q("SELECT id,date,sport,name,duration_s,distance_m,avg_hr,intensity,source,hard,structure,z1_s,z2_s,z3_s FROM activities WHERE user_id=? "
                "AND duplicate_of IS NULL AND date>=? AND date<=? ORDER BY start_utc", (uid, week_start.isoformat(), last.isoformat()))
    days = []
    for i in range(7):
        d = (week_start + dt.timedelta(days=i)).isoformat()
        days.append({"date": d, "weekday": WD[i], "weather": wx[i],
                     "sessions": [s for s in sess if s["date"] == d],
                     "activities": [a for a in acts if a["date"] == d]})
    return {"week_start": week_start.isoformat(), "today": today.isoformat(),
            "summary": json.loads(w["summary"]) if w else None, "days": days}


def clear_future(uid):
    """Kommande veckor byggs om nästa gång de visas. Fästa pass ligger kvar."""
    nxt = (monday_of(dt.date.today()) + dt.timedelta(days=7)).isoformat()
    db.run("DELETE FROM plan_sessions WHERE user_id=? AND date>=? AND status='planned' AND pinned=0", (uid, nxt))
    db.run("DELETE FROM plan_weeks WHERE user_id=? AND week_start>=?", (uid, nxt))


def replan_current(uid):
    today = dt.date.today()
    reqs = db.get(uid, "plan_requests", []) or []
    if any(r.get("date", "") < today.isoformat() for r in reqs):
        db.put(uid, "plan_requests", [r for r in reqs if r.get("date", "") >= today.isoformat()])
    r = build_week(uid, monday_of(today), today, replan=True)
    clear_future(uid)
    return r
