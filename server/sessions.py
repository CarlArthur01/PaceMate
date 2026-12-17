"""Passbibliotek. Varje pass har syfte, uppvärmning, huvuddel med fart och puls, nedvarvning och känsla.

Löppassen styrs i första hand på fart (pulsen släpar efter i intervaller), med puls som tak på lugna pass
och ansträngning (1-10) som kontroll. Passen blir längre steg för steg inom varje fas.
"""
from . import exercises as X
from . import fitness as F


def _pace(A, key):
    v = (A.get("paces") or {}).get(key)
    return F.rng(v) if v else None


def _mid(A, key, default):
    v = (A.get("paces") or {}).get(key)
    return (v[0] + v[1]) / 2.0 if v else default


def _hr(A, lo, hi=None, pre=" Puls "):
    t = F.hr(A, lo, hi)
    return (pre + t + ".") if t else ""


def _mk(sport, kind, title, lines, dur, km, intensity, hard, detail=None):
    return {"sport": sport, "kind": kind, "title": title, "description": "\n".join(l for l in lines if l),
            "duration_min": int(round(dur)), "distance_km": round(km, 1) if km else None, "intensity": intensity, "hard": hard,
            "detail": detail}


def _b(label, minutes, zone):
    """Ett block i passets profil: namn, minuter och pulszon 1-5."""
    return {"l": label, "m": round(max(0.5, minutes), 1), "z": zone}


def _d(pace=None, hr=None, feel=None, blocks=None, extra=None):
    """Strukturerad passinfo för gränssnittet: mål (fart, puls, känsla) och block för profilen."""
    t = [{"k": k, "v": v} for k, v in (("Fart", pace), ("Puls", hr), ("Känsla", feel)) if v]
    d = {"targets": t, "blocks": blocks or []}
    d.update(extra or {})
    return d


def _warm(A):
    e = _pace(A, "easy")
    return "Uppvärmning: 15 min lugn jogg%s, sedan 4 stegringslopp på 15–20 s upp till passets fart." % ((" (" + e + ")") if e else "")


def easy(A, km, strides=False, recovery=False):
    key = "recovery" if recovery else "easy"
    pace, ep = _pace(A, key), _mid(A, key, 400)
    cap = F.hr(A, 1, 1 if recovery else 2)
    lines = ["Syfte: %s" % ("återhämtning. Passet ska göra dig piggare, inte tröttare." if recovery else
                           "aerob bas. Lugna kilometer bygger uthållighet utan att ta kraft från de hårda passen."),
             "Huvuddel: %s km%s.%s" % (("%.1f" % km).replace(".", ","), (" i " + pace) if pace else " i lugn fart",
                                       (" Håll pulsen %s hela passet. Går den över: sakta ned, gå i backarna om det behövs. Pulsen är taket, farten får bli vad den blir." % cap) if cap else ""),
             "Avslutning: 6 stegringslopp på 20 s, avslappnat snabbt%s, med gåvila tillbaka. Håller benen snabba utan att trötta." % ((" (ca " + _pace(A, "strides") + ")") if _pace(A, "strides") else "") if strides else "",
             "Känsla: %s av 10. Du ska kunna prata i hela meningar." % ("2–3" if recovery else "3–4")]
    return _mk("run", "easy", "Återhämtningslöpning" if recovery else "Lugn distans", lines, km * ep / 60, km, "Z1", 0,
               detail=_d(pace, cap, "2–3 av 10" if recovery else "3–4 av 10",
                         [_b("Återhämtning" if recovery else "Lugn distans", km * ep / 60, 1 if recovery else 2)] + ([_b("6 stegringslopp", 4, 4)] if strides else [])))


def long_run(A, km, variant="lugn"):
    ep = _mid(A, "easy", 400)
    pace, cap = _pace(A, "easy"), F.hr(A, 1, 2)
    kmt = ("%.1f" % km).replace(".", ",")
    if variant == "progressiv":
        last = max(2.0, round(km * 0.25))
        lines = ["Syfte: uthållighet och förmåga att hålla farten på trötta ben.",
                 "Huvuddel: %s km. De första %s km lugnt%s%s. De sista %g km i jämn maratonansträngning%s%s." % (
                     kmt, ("%.1f" % (km - last)).replace(".", ","), (" i " + pace) if pace else "", (", puls " + cap) if cap else "", last,
                     (" (" + _pace(A, "steady") + ")") if _pace(A, "steady") else "", _hr(A, 3, 3, ", puls ").rstrip(".")),
                 "Energi: drick under passet om det är längre än 75 min.",
                 "Känsla: 4 av 10 i början, 6 av 10 på slutet. Kontrollerat, aldrig ansträngt."]
        title, dur = "Långpass med fartökning", ((km - last) * ep + last * _mid(A, "steady", ep * 0.88)) / 60
        blocks = [_b("Lugnt, %g km" % round(km - last, 1), (km - last) * ep / 60, 2), _b("Maratonansträngning, %g km" % last, last * _mid(A, "steady", ep * 0.88) / 60, 3)]
        tg = (pace, cap, "4 av 10, sedan 6 av 10")
    elif variant == "loppfart":
        reps = 2 if km < 16 else 3
        lines = ["Syfte: vänja kroppen vid loppfart mitt i ett långt pass.",
                 "Huvuddel: %s km totalt. Börja med 5 km lugnt%s. Sedan %d×3 km i halvmarafart%s med 1 km lugn jogg emellan. Resten lugnt." % (
                     kmt, (" i " + pace) if pace else "", reps, (" (" + _pace(A, "hm") + ")") if _pace(A, "hm") else ""),
                 "Energi: ta med sportdryck eller gel och öva det du tänker använda på loppet.",
                 "Känsla: loppfarten ska kännas som 6–7 av 10, kontrollerad."]
        title, dur = "Långpass med loppfart", ((km - reps * 3) * ep + reps * 3 * _mid(A, "hm", ep * 0.85)) / 60
        hmm = _mid(A, "hm", ep * 0.85)
        blocks = [_b("Lugnt, 5 km", 5 * ep / 60, 2)]
        for i in range(reps):
            blocks.append(_b("Halvmarafart, 3 km", 3 * hmm / 60, 4))
            if i < reps - 1:
                blocks.append(_b("Lugn jogg, 1 km", ep / 60, 1))
        rest_km = km - 5 - reps * 3 - (reps - 1)
        if rest_km > 0.3:
            blocks.append(_b("Lugnt, %g km" % round(rest_km, 1), rest_km * ep / 60, 2))
        tg = (_pace(A, "hm"), F.hr(A, 3, 4), "6–7 av 10 i loppfart")
    else:
        lines = ["Syfte: uthållighet. Det viktigaste passet för att orka hela distansen.",
                 "Huvuddel: %s km lugnt hela vägen%s.%s Börja långsammare än du tror." % (
                     kmt, (" i " + pace) if pace else "", (" Puls %s." % cap) if cap else ""),
                 "Energi: drick under passet om det är längre än 75 min.",
                 "Känsla: 3–4 av 10. Du ska kunna prata hela vägen."]
        title, dur = "Långpass", km * ep / 60
        blocks = [_b("Lugnt hela vägen", dur, 2)]
        tg = (pace, cap, "3–4 av 10")
    return _mk("run", "long", title, lines, dur, km, "Z1", 1, detail=_d(tg[0], tg[1], tg[2], blocks))


THRESHOLD_STEPS = [(3, 8, 2), (4, 8, 2), (3, 10, 2), (5, 8, 2), (4, 10, 2), (2, 15, 3), (3, 12, 2), (2, 20, 3)]
VO2_STEPS = [(6, 2, 2), (5, 3, 2), (6, 3, 2), (5, 4, 3), (4, 5, 3), (6, 4, 3)]
RACE_STEPS = [(3, 3), (2, 5), (4, 3), (3, 4), (1, 10)]            # antal × km i halvmarafart


def _interval(A, kind_title, purpose, reps, work_min, rest_min, pace_key, hr_txt, feel, intensity, tail=""):
    ep = _mid(A, "easy", 400)
    wp = _mid(A, pace_key, ep * 0.8)
    pace = _pace(A, pace_key)
    work = reps * work_min
    dur = 15 + 3 + work + (reps - 1) * rest_min + 10
    km = (25 * 60 / ep) + work * 60 / wp + (reps - 1) * rest_min * 60 / (ep * 1.1) + 0.5
    lines = ["Syfte: " + purpose, _warm(A),
             "Huvuddel: %d×%d min%s med %s min lugn jogg emellan.%s Jämn fart: sista intervallen ska gå lika fort som första.%s" % (
                 reps, work_min, (" i " + pace) if pace else "", str(rest_min).replace(".", ","), hr_txt, tail),
             "Nedvarvning: 10 min lugn jogg.", "Känsla: " + feel]
    z = 4 if intensity == "Z2" else 5
    blocks = [_b("Uppvärmning", 15, 2), _b("Stegringslopp", 3, 3)]
    for i in range(reps):
        blocks.append(_b("%d min %s" % (work_min, "tröskel" if z == 4 else "hårt"), work_min, z))
        if i < reps - 1:
            blocks.append(_b("Vila, lugn jogg", rest_min, 1))
    blocks.append(_b("Nedvarvning", 10, 1))
    return _mk("run", "quality", kind_title, lines, dur, km, intensity, 1,
               detail=_d(pace, F.hr(A, z), feel.split(".")[0], blocks, {"work_min": work}))


def threshold(A, step, max_work=40):
    opts = [s for s in THRESHOLD_STEPS if s[0] * s[1] <= max_work] or THRESHOLD_STEPS[:1]
    r, w, rest = opts[min(step, len(opts) - 1)]
    return _interval(A, "Tröskelintervaller %d×%d min" % (r, w),
                     "höja tröskeln, alltså den fart du kan hålla länge. Den enskilt viktigaste egenskapen för halvmaraton.",
                     r, w, rest, "threshold", _hr(A, 4, 4, " Pulsen stiger under varje intervall och ska landa på ").replace(".", " mot slutet, inte över."),
                     "7 av 10. Ansträngt men kontrollerat, du ska kunna säga några ord. Känns det som 9 går du för fort.", "Z2",
                     " Styr på farten, pulsen släpar efter i början.")


def vo2(A, step, max_work=24):
    opts = [s for s in VO2_STEPS if s[0] * s[1] <= max_work] or VO2_STEPS[:1]
    r, w, rest = opts[min(step, len(opts) - 1)]
    return _interval(A, "Intervaller %d×%d min" % (r, w),
                     "höja syreupptaget, taket för din kondition. Ger också fartreserv så att loppfarten känns lättare.",
                     r, w, rest, "vo2", _hr(A, 5, 5, " Pulsen når ").replace(".", " i slutet av intervallerna."),
                     "8–9 av 10. Hårt, enstaka ord. Du ska klara alla intervaller i samma fart.", "Z3",
                     " Gå eller jogga mycket lugnt i vilan.")


def hills(A, step):
    n = min(6 + step, 10)
    ep = _mid(A, "easy", 400)
    lines = ["Syfte: löpstyrka och löpekonomi med låg skaderisk. Backen ger kraft utan hög fart.", _warm(A),
             "Huvuddel: %d×60 s uppför en backe med 4–6 %% lutning, i en ansträngning som motsvarar 5 km-fart. Jogga lugnt ned som vila. Kort steg, hög frekvens, driv med armarna." % n,
             "Nedvarvning: 10–15 min lugn jogg.", "Känsla: 8 av 10 i backen, full återhämtning på vägen ned."]
    dur = 18 + n * 3 + 12
    blocks = [_b("Uppvärmning", 15, 2), _b("Stegringslopp", 3, 3)]
    for i in range(n):
        blocks += [_b("Backe 60 s", 1, 5), _b("Jogg ned", 2, 1)]
    blocks.append(_b("Nedvarvning", 12, 1))
    return _mk("run", "quality", "Backintervaller %d×60 s" % n, lines, dur, dur * 60 / (ep * 1.05), "Z3", 1,
               detail=_d("5 km-ansträngning", None, "8 av 10", blocks, {"work_min": n}))


def race_pace(A, step, goal_pace=None, short=False):
    k, km = (3, 2) if short else RACE_STEPS[min(step, len(RACE_STEPS) - 1)]
    ep = _mid(A, "easy", 400)
    hp = goal_pace or _mid(A, "hm", ep * 0.85)
    pace = (F.fmt(hp - 2) + "–" + F.fmt(hp + 2) + "/km") if (goal_pace or _pace(A, "hm")) else None
    rest_txt = " med 3 min lugn jogg emellan" if k > 1 else ""
    lines = ["Syfte: lära in loppfarten så att den sitter i kroppen och känns kontrollerad på tävlingsdagen.", _warm(A),
             "Huvuddel: %s km i halvmarafart%s%s.%s Öva att hålla exakt fart utan att titta på klockan hela tiden." % (
                 ("%d×%d" % (k, km)) if k > 1 else str(km), (" (" + pace + ")") if pace else "", rest_txt, _hr(A, 3, 4)),
             "Nedvarvning: 10 min lugn jogg.", "Känsla: 6–7 av 10. Ska kännas som att du hade kunnat fortsätta."]
    work_km = k * km
    dur = 18 + work_km * hp / 60 + (k - 1) * 3 + 10
    title = ("Loppfart %d×%d km" % (k, km)) if k > 1 else "Loppfart %d km" % km
    blocks = [_b("Uppvärmning", 15, 2), _b("Stegringslopp", 3, 3)]
    for i in range(k):
        blocks.append(_b("Loppfart, %d km" % km, km * hp / 60, 4))
        if i < k - 1:
            blocks.append(_b("Vila, lugn jogg", 3, 1))
    blocks.append(_b("Nedvarvning", 10, 1))
    return _mk("run", "quality", title, lines, dur, 28 * 60 / ep + work_km + (k - 1) * 0.45, "Z2", 1,
               detail=_d(pace, F.hr(A, 3, 4), "6–7 av 10", blocks, {"work_min": round(work_km * hp / 60)}))


def opener(A, goal_pace=None):
    hp = goal_pace or _mid(A, "hm", 340)
    lines = ["Syfte: väcka kroppen inför loppet utan att trötta den.",
             "Huvuddel: 20 min lugn jogg, sedan 4×1 min i loppfart (%s/km) med 2 min lugn jogg emellan. 5 min lugnt." % F.fmt(hp),
             "Känsla: lätt. Du ska vilja springa mer när du är klar."]
    blocks = [_b("Lugn jogg", 20, 2)] + [x for i in range(4) for x in (_b("Loppfart 1 min", 1, 4), _b("Lugn jogg", 2, 1))][:-1] + [_b("Lugnt", 5, 1)]
    return _mk("run", "quality", "Skärpning", lines, 36, 36 * 60 / (_mid(A, "easy", 400)), "Z2", 1,
               detail=_d(F.fmt(hp) + "/km i loppfartsdelarna", None, "lätt", blocks))


def test30(A):
    ep = _mid(A, "easy", 400)
    lines = ["Syfte: mäta din tröskelfart och tröskelpuls så att alla farter och zoner blir exakta i stället för skattade.",
             "Uppvärmning: 15 min lugn jogg och 4 stegringslopp. Stoppa och spara uppvärmningen som ett eget pass.",
             "Huvuddel: starta ett nytt pass på klockan och spring 30 min så långt du kan i jämn fart, helst på plan mark eller bana. Öppna behärskat: de första 10 minuterna ska kännas för lätta. Spara passet direkt efter 30 min.",
             "Nedvarvning: 10 min lugn jogg som eget pass.",
             "Känsla: 9 av 10 på slutet. Appen läser av fart och puls från 30-minuterspasset och uppdaterar dina zoner."]
    T = (A.get("paces") or {}).get("threshold")
    return _mk("run", "test", "Tröskeltest 30 min", lines, 58, 25 * 60 / ep + 1800 / ((T[0] if T else ep * 0.8) * 0.97), "Z3", 1,
               detail=_d("jämn, så fort du orkar i 30 min", None, "9 av 10 på slutet",
                         [_b("Uppvärmning (eget pass)", 15, 2), _b("Stegringslopp", 3, 3), _b("Test: 30 min jämnt", 30, 5), _b("Nedvarvning (eget pass)", 10, 1)]))


def race(goal, A):
    tt = goal.get("target_time_s")
    goal = dict(goal, distance_km=goal.get("distance_km") or 21.0975)
    hp = (tt / goal["distance_km"]) if tt else _mid(A, "hm", 360)
    lines = ["Tävlingsdag: %g km%s." % (goal["distance_km"], (", måltid " + F.clock(tt)) if tt else ""),
             "Upplägg: första 3 km 5 s/km långsammare än målfart (%s/km), sedan målfart. Från 16 km springer du på känsla." % F.fmt(hp),
             "Uppvärmning: 10 min lugn jogg och 3 stegringslopp, klart 15 min före start.",
             "Energi: drick vid varje station och ta gel ungefär var 40:e minut om du övat på det."]
    total = (tt or goal["distance_km"] * hp) / 60
    return _mk("run", "race", goal["title"], lines, total, goal["distance_km"], "Z3", 1,
               detail=_d(F.fmt(hp) + "/km", None, None, [_b("3 km kontrollerat", 3 * (hp + 5) / 60, 3), _b("Målfart", total - 3 * (hp + 5) / 60, 4)]))


def ride(A, minutes, indoor=False):
    cap = F.hr(A, 1, 2)
    lines = ["Syfte: aerob träning utan stötbelastning. Bygger kondition och sparar benen från löpningens slitage.",
             "Huvuddel: %d min jämnt och lugnt, kadens 85–95.%s" % (minutes, (" Puls på cykel ligger ofta 5–10 slag lägre än i löpning: håll dig %s." % cap) if cap else ""),
             "Känsla: 3–4 av 10. Du ska kunna prata hela tiden."]
    return _mk("ride", "ride", "Cykel inne" if indoor else "Distanscykel", lines, minutes, None, "Z1", 0,
               detail=_d(None, cap, "3–4 av 10", [_b("Jämnt och lugnt, kadens 85–95", minutes, 2)]))


def cross(A, minutes):
    cap = F.hr(A, 1, 2)
    lines = ["Syfte: aerob träning utan stötbelastning när vädret inte tillåter cykling ute.",
             "Huvuddel: %d min på crosstrainer, roddmaskin eller motionscykel. Jämnt och lugnt%s." % (minutes, (", puls " + cap) if cap else ""),
             "Känsla: 3–4 av 10."]
    return _mk("other", "cross", "Kondition inne", lines, minutes, None, "Z1", 0,
               detail=_d(None, cap, "3–4 av 10", [_b("Crosstrainer, rodd eller motionscykel", minutes, 2)]))


def strength(kind, phase, step, gym=True, avoid=None, minutes=None):
    """Periodiserad styrka: tillvänjning -> maxstyrka -> underhåll med explosivitet. Övningarna kommer från exercises.py."""
    stage = X.stage_for(phase, step)
    minutes = int(minutes or (50 if kind == "strength_legs" else 45))
    rows = X.program(kind, stage, gym, minutes)
    if kind == "strength_legs":
        title = "Styrka ben: " + stage
        purpose = "löpekonomi och tåliga ben. Tung styrka gör varje löpsteg billigare och skyddar mot överbelastning."
    elif kind == "strength_push":
        title = "Styrka push: bröst, axlar, triceps"
        purpose = "pressande överkropp och bål. Lätt för benen."
    elif kind == "strength_pull":
        title = "Styrka pull: rygg, biceps"
        purpose = "dragande överkropp, hållning och bål. Lätt för benen."
    else:
        title = "Styrka överkropp och bål"
        purpose = "hållning och bålstabilitet så att löpsteget håller ihop när du blir trött. Lätt för benen."
    lines = ["Syfte: " + purpose, "Block: %s. %s" % (stage, X.STAGE_INFO[stage]),
             "Uppvärmning: " + " ".join(X.WARMUP), "Huvuddel:\n" + X.as_text(rows),
             "Stegring: höj vikten 2,5–5 % när du klarar alla set med angiven marginal kvar." if kind == "strength_legs" else "",
             ("Hoppa över övningar som känns i %s." % avoid) if avoid else ""]
    est = 8 + sum(r["sets"] * (0.7 + {"90 s": 1.5, "60 s": 1.0, "45 s": 0.75, "30 s": 0.5}.get(r["rest"], 2.5)) for r in rows)
    return _mk("strength", kind, title, lines, min(minutes, max(25, est)), None, "styrka", 0,
               detail={"targets": [{"k": "Block", "v": stage}, {"k": "Övningar", "v": str(len(rows))},
                                   {"k": "Set totalt", "v": str(sum(r["sets"] for r in rows))}],
                       "stage": stage, "stage_info": X.STAGE_INFO[stage], "warmup": X.WARMUP, "exercises": rows, "avoid": avoid, "blocks": []})
