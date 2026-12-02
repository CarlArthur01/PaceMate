"""Formankare: tröskelfart, tröskelpuls, pulszoner och träningsfarter.

Intensitet förankras i tröskeln, inte i procent av maxpuls. Var trösklarna ligger i procent av maxpuls skiljer
mycket mellan personer, så fasta procentsatser ger fel belastning för många (Iannetta m.fl. 2020).
- Tröskelfart: den fart du håller i ungefär 60 minuter. Räknas från bästa 5 km eller 10 km de senaste 10 veckorna,
  ett lopp eller ett test, med Riegels formel (väl kalibrerad upp till halvmaraton, Vickers & Vertosick 2016).
- Tröskelpuls (LTHR): från test eller egen inmatning, annars skattad från dina hårdaste jämna pass.
- Pulszoner: fem zoner i procent av tröskelpuls enligt Friel. Farter: i relation till tröskelfart.
"""
import datetime as dt
import json

from . import analysis, db, streams

RIEGEL = 1.06
ZONE_NAMES = ["Återhämtning", "Lugn distans", "Tempo", "Tröskel", "VO2max"]
# Gränser som andel av tröskelpulsen (LT2): zon 1 under 85 %, zon 2 85–90 % (upp till ungefär första tröskeln),
# zon 3 90–95 %, zon 4 95–102 % (tröskelarbete), zon 5 över 102 % upp till maxpuls (intervaller nära VO2max).
ZONE_PCT = [0.85, 0.90, 0.95, 1.02]


def riegel(t1, d1, d2):
    return t1 * (d2 / d1) ** RIEGEL


def t_pace_from(km, time_s):
    """Fart (s/km) som kan hållas i 60 minuter, givet en prestation."""
    d60 = km * (3600.0 / time_s) ** (1 / RIEGEL)
    return 3600.0 / d60


def fmt(s):
    s = int(round(s))
    return "%d:%02d" % (s // 60, s % 60)


def rng(pair, unit="/km"):
    lo, hi = pair
    return "%s–%s%s" % (fmt(lo), fmt(hi), unit)


def clock(s):
    s = int(round(s))
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60) if s >= 3600 else fmt(s)


def anchors(uid, today=None):
    today = today or dt.date.today()
    p = db.profile(uid)
    out = {"notes": []}
    # ---------- tröskelfart ----------
    cands = []          # (tröskelfart, beskrivning, datum, säkerhet)
    own_pace = False
    if p.get("threshold_pace_s"):
        tt = db.get(uid, "threshold_test") or {}
        if p.get("t_pace_source") == "test" and tt.get("t_pace") == p["threshold_pace_s"]:
            desc = "tröskeltestet: %.2f km på %s (%s/km), omräknat till fart för 60 min" % (tt["dist_m"] / 1000.0, clock(tt["dur_s"]), fmt(tt["pace_s"]))
            if (today - dt.date.fromisoformat(p.get("threshold_date") or today.isoformat())).days <= 70:
                cands.append((float(p["threshold_pace_s"]), desc, p.get("threshold_date") or today.isoformat(), 3))
        else:
            own_pace = True
            cands.append((float(p["threshold_pace_s"]), "angiven av dig", p.get("threshold_date") or today.isoformat(), 4))
    if p.get("bench_km") and p.get("bench_time_s"):
        bd = p.get("bench_date") or today.isoformat()
        if (today - dt.date.fromisoformat(bd)).days <= 150:
            cands.append((t_pace_from(float(p["bench_km"]), float(p["bench_time_s"])),
                          "lopp %g km på %s" % (p["bench_km"], clock(p["bench_time_s"])), bd, 3))
    since = (today - dt.timedelta(days=70)).isoformat()
    for a in db.q("SELECT date,raw,distance_m,duration_s FROM activities WHERE user_id=? AND sport='run' AND duplicate_of IS NULL AND date>=?", (uid, since)):
        try:
            raw = json.loads(a["raw"]) if a["raw"] else {}
        except ValueError:
            raw = {}
        for key, km in (("fastestSplit_5000", 5.0), ("fastestSplit_10000", 10.0), ("fastestSplit_21098", 21.0975)):
            t = raw.get(key)
            if t and 600 < t < 4 * 3600:
                cands.append((t_pace_from(km, t), "bästa %g km i träning, %s" % (km, clock(t)), a["date"], 2))
    # Sekunddata: längsta sträcka på 20, 30, 40 och 60 sammanhängande minuter i varje pass. Det du har sprungit visar
    # vad du klarar, så den snabbaste omräknade farten de senaste 10 veckorna gäller. Gamla bästa faller bort efter 10 veckor.
    for r in db.q("SELECT s.summary, a.date FROM activity_streams s JOIN activities a ON a.id=s.activity_id "
                  "WHERE s.user_id=? AND s.status='ok' AND a.sport='run' AND a.duplicate_of IS NULL AND a.date>=?", (uid, since)):
        try:
            bw = json.loads(r["summary"] or "{}").get("best_win") or {}
        except ValueError:
            bw = {}
        for secs, m in bw.items():
            secs = int(secs)
            if m and m / secs > 1.8:            # minst ungefär 9:15/km, annars är det inte en ansträngning
                cands.append((t_pace_from(m / 1000.0, secs), "%.2f km på %d min i ett pass (%s/km)" % (m / 1000.0, secs // 60, fmt(secs / m * 1000)), r["date"], 2))
    if cands:
        manual = [c for c in cands if c[3] == 4]          # ditt eget värde går före, annars det snabbaste du visat
        best = min(manual or cands, key=lambda c: c[0])
        age = (today - dt.date.fromisoformat(best[2])).days
        near = len({c[2] for c in cands if c[0] <= best[0] * 1.02})      # olika dagar som pekar på samma fart
        out.update({"t_pace": round(best[0], 1), "t_source": "%s (%s)" % (best[1], best[2]),
                    "confidence": "hög" if (best[3] >= 3 or near >= 2) and age <= 56 else "medel" if age <= 56 else "låg",
                    "t_support": near})
    else:
        pat_runs = db.q("SELECT duration_s,distance_m FROM activities WHERE user_id=? AND sport='run' AND duplicate_of IS NULL AND distance_m>3000 AND date>=?",
                        (uid, (today - dt.timedelta(days=90)).isoformat()))
        if pat_runs:
            paces = sorted(r["duration_s"] / (r["distance_m"] / 1000) for r in pat_runs)
            out.update({"t_pace": round(paces[len(paces) // 2] * 0.90, 1), "t_source": "skattad från din vanliga löpfart", "confidence": "låg"})
        else:
            out.update({"t_pace": None, "t_source": "ingen löpdata ännu", "confidence": "låg"})
    T = out["t_pace"]
    if T:
        db.cache_put("tpace:%d" % uid, {"v": T})
    # ---------- tröskelpuls och pulszoner ----------
    info = analysis.lthr_info(uid, T)
    lthr = info["lthr"]
    mhr = analysis.max_hr(uid)
    obs = db.one("SELECT MAX(max_hr) m FROM activities WHERE user_id=? AND duplicate_of IS NULL AND max_hr BETWEEN 120 AND 230 AND date>=?",
                 (uid, (today - dt.timedelta(days=180)).isoformat()))
    obs = obs["m"] if obs else None
    om = analysis.observed_max_hr(uid)
    rest, rest_src = resting_hr(uid)
    out["lthr_evidence"] = info.get("evidence") or []
    hp = hr_pace_check(uid)
    if hp and T:
        out["hr_at_tpace"] = round(hp["a"] + hp["b"] * 1000.0 / T)
        # Friels tröskelpuls hör ihop med farten i ett 30-minuterstest, inte 60-minutersfarten. Jämför därför där.
        out["pace30"] = round(T / 2 ** (RIEGEL - 1), 1)
        out["hr_at_pace30"] = round(hp["a"] + hp["b"] * 1000.0 / out["pace30"])
        out["hr_pace_fit"] = hp
    out.update({"lthr": round(lthr) if lthr else None, "lthr_source": info["source"], "lthr_confidence": info["confidence"],
                "hrmax": round(mhr) if mhr else None, "hrmax_observed": round(om["hr"]) if om else (round(obs) if obs else None),
                "hrmax_source": "angiven av dig" if p.get("max_hr") else ("högsta puls hållen i 5 s, %s" % om["date"]) if om else "högsta puls i passen",
                "hr_rest": round(rest) if rest else None, "hr_rest_source": rest_src, "test": db.get(uid, "threshold_test")})
    if lthr and mhr and rest:
        out["lthr_pct_hrr"] = round((lthr - rest) / (mhr - rest) * 100)
    g = analysis.garmin_zones(uid)
    if g:
        f = g["floors"]
        out["watch_zones"] = [{"z": k + 1, "lo": f[k], "hi": (f[k + 1] - 1) if k < 4 else (g.get("max") or mhr)} for k in range(5)]
        out["watch_method"] = {"HR_MAX": "procent av maxpuls", "HR_RESERVE": "pulsreserv", "LACTATE_THRESHOLD": "tröskelpuls"}.get(
            str(g.get("method") or "").upper(), str(g.get("method") or ""))
    zones = []
    if lthr:
        b = [int(round(lthr * x)) for x in ZONE_PCT]
        top = int(round(mhr)) if mhr and mhr > b[3] else None
        los = [None, b[0], b[1] + 1, b[2] + 1, b[3] + 1]
        his = [b[0] - 1, b[1], b[2], b[3], top]
        zones = [{"z": k + 1, "name": ZONE_NAMES[k], "lo": los[k], "hi": his[k]} for k in range(5)]
    out["zones"] = zones
    if info.get("test") and info.get("lower_bound") and info["lower_bound"] > info["test"] + 1:
        out["notes"].append("Tröskelpulsen är höjd från testets %d till %d: du har hållit minst %d i 20 minuter i vanliga pass, så testet var "
                            "troligen inte maximalt. Värdet räknas om när nya pass kommer in." % (info["test"], round(lthr), info["lower_bound"]))
    if out.get("hr_at_pace30") and lthr and abs(out["hr_at_pace30"] - lthr) >= 5:
        out["notes"].append("Kontroll: i dina jämna pass brukar pulsen i 30-minutersfart %s/km vara cirka %d, mot tröskelpulsen %d (±%d). "
                            "Skillnaden är stor nog för att ett nytt test är värt att göra." % (
                                fmt(out["pace30"]), out["hr_at_pace30"], round(lthr), round(out["hr_pace_fit"]["sd"])))
    if not p.get("max_hr") and om:
        out["notes"].append("Maxpulsen %d är den högsta du hållit i 5 sekunder det senaste året. Din verkliga maxpuls kan vara något högre. "
                            "Zonerna utgår från tröskelpulsen, så maxpulsen påverkar bara zon 5:s övre gräns." % round(om["hr"]))
    # ---------- farter ----------
    if T:
        out["paces"] = {"recovery": (T * 1.33, T * 1.45), "easy": (T * 1.20, T * 1.33), "steady": (T * 1.07, T * 1.12),
                        "threshold": (T * 0.99, T * 1.02), "vo2": (T * 0.91, T * 0.94), "strides": (T * 0.84, T * 0.88)}
        t5 = riegel(3600.0, 3600.0 / T, 5.0)
        out["pred"] = {"5 km": t5, "10 km": riegel(t5, 5, 10), "Halvmaraton": riegel(t5, 5, 21.0975)}
        out["paces"]["hm"] = (out["pred"]["Halvmaraton"] / 21.0975 - 2, out["pred"]["Halvmaraton"] / 21.0975 + 3)
        out["paces"]["10k"] = (out["pred"]["10 km"] / 10 - 2, out["pred"]["10 km"] / 10 + 2)
    else:
        out["paces"], out["pred"] = {}, {}
    if out["confidence"] != "hög":
        out["notes"].append("Farterna är skattade från träningspass och kan vara försiktiga. Ett 30-minuterstest eller ett lopp ger exakta värden.")
    if out.get("lthr_confidence") != "hög" and out.get("lthr"):
        out["notes"].append("Tröskelpulsen bygger på: %s. Ett nytt 30-minuterstest där du tar i fullt ut gör den säkrare." % out["lthr_source"])
    return out


def hr(A, z_lo, z_hi=None):
    """Pulsintervall för zon z_lo till z_hi, t.ex. hr(A, 1, 2) -> 'under 152'."""
    Z = A.get("zones") or []
    if not Z:
        return None
    z_hi = z_hi or z_lo
    lo, hi = Z[z_lo - 1]["lo"], Z[z_hi - 1]["hi"]
    if lo is None:
        return "under %d" % (hi + 1)
    if hi is None:
        return "över %d" % lo
    return "%d–%d" % (lo, hi)


def _mean_hr(cols, s, e):
    v = [h for t, h in zip(cols["t"], cols.get("hr") or []) if s <= t < e and h is not None]
    return sum(v) / len(v) if v else None


def test_from_streams(uid, aid):
    """Tröskeltest enligt Friel: 30 min jämnt och så hårt som möjligt.
    Testet hittas som passets snabbaste sammanhängande 30 minuter, så uppvärmning och nedvarvning får ingå i passet.
    Tröskelpuls = snittpuls de sista 20 minuterna. Tröskelfart = farten du orkar i 60 min (Daniels T-fart), räknad från
    testets 30 minuter med Riegels formel. Den är därför något långsammare än farten i själva testet."""
    cols, _ = streams.load(uid, aid)
    if not cols or not cols.get("hr") or not cols.get("dist"):
        return None
    w = streams.fastest_window(cols, 1800)
    if not w and cols["t"][-1] >= 1200:                      # kortare test: hela passet om minst 20 min
        w = streams.fastest_window(cols, cols["t"][-1] - 1)
    if not w or w[2] < 2000:
        return None
    s, e, m = w
    hr20 = _mean_hr(cols, e - 1200, e)
    if not hr20:
        return None
    a = db.one("SELECT date FROM activities WHERE id=?", (aid,))

    def pace(x, y):
        i, j = streams._idx(cols["t"], x, y)
        d = [v for v in cols["dist"][i:j] if v is not None]
        return round((y - x) / (d[-1] - d[0]) * 1000, 1) if len(d) > 1 and d[-1] > d[0] else None
    return {"pace_first10": pace(s, s + 600), "pace_last10": pace(e - 600, e),"activity_id": aid, "date": a["date"] if a else None, "start_s": s, "end_s": e, "dur_s": e - s, "dist_m": round(m),
            "pace_s": round((e - s) / m * 1000, 1), "hr_last20": round(hr20, 1), "hr_all": round(_mean_hr(cols, s, e), 1),
            "hr_first10": round(_mean_hr(cols, s, s + 600) or 0, 1), "hr_last5": round(_mean_hr(cols, e - 300, e) or 0, 1),
            "lthr": int(round(hr20)), "t_pace": round(t_pace_from(m / 1000.0, e - s), 1)}


def record_tests(uid):
    """Läser av genomförda tröskeltest och uppdaterar tröskelfart och tröskelpuls i profilen."""
    cleanup_profile(uid)
    seen = db.get(uid, "tests_seen_v2", []) or []
    rows = db.q("SELECT ps.id, a.id aid, a.source, a.duration_s, a.distance_m, a.avg_hr, a.date FROM plan_sessions ps "
                "JOIN activities a ON a.id=ps.activity_id WHERE ps.user_id=? AND ps.kind='test' AND ps.status='done' ORDER BY a.date", (uid,))
    changed = False
    for r in rows:
        if r["id"] in seen:
            continue
        res = test_from_streams(uid, r["aid"])
        if res is None:
            st = db.one("SELECT status FROM activity_streams WHERE activity_id=?", (r["aid"],))
            age = (dt.date.today() - dt.date.fromisoformat(r["date"])).days
            if r["source"] in ("garmin", "wahoo") and not st and age <= 7:
                continue                                       # sekunddatan är inte hämtad än: försök igen senare
            if r["distance_m"] and r["avg_hr"] and 24 * 60 <= r["duration_s"] <= 36 * 60:   # reserv: hela passet var testet
                res = {"activity_id": r["aid"], "date": r["date"], "dur_s": r["duration_s"], "dist_m": r["distance_m"],
                       "pace_s": round(r["duration_s"] / r["distance_m"] * 1000, 1), "lthr": int(round(r["avg_hr"] * 1.01)),
                       "t_pace": round(t_pace_from(r["distance_m"] / 1000.0, r["duration_s"]), 1), "approx": True}
        seen.append(r["id"])
        if not res:
            continue
        p = db.get(uid, "profile", {}) or {}
        p.update({"threshold_pace_s": res["t_pace"], "threshold_date": r["date"], "lthr": res["lthr"],
                  "lthr_source": "test", "t_pace_source": "test"})
        db.put(uid, "profile", p)
        db.put(uid, "threshold_test", res)
        changed = True
    db.put(uid, "tests_seen_v2", seen)
    return changed


def cleanup_profile(uid):
    """Tar bort maxpuls som kopierats automatiskt från klockans inställning (oftast 220 minus ålder)."""
    p = db.get(uid, "profile", {}) or {}
    g = db.get(uid, "garmin_hr_zones")
    gmax = analysis.deep_find(g, ["maxHeartRateUsed"]) if g else None
    if p.get("max_hr") and gmax and abs(float(p["max_hr"]) - float(gmax)) < 0.5 and not p.get("max_hr_user"):
        p.pop("max_hr")
        db.put(uid, "profile", p)
        return True
    return False


def hr_pace_check(uid, days=42):
    """Puls mot fart i jämna 5-minutersblock (efter 10 min, svalt väder) de senaste 6 veckorna. Rak linje puls = a + b * fart.
    Används som kontroll av tröskelpulsen, inte för att sätta den: pulsen hinner sällan stabilisera sig helt på 5 minuter."""
    c = db.cache_get("hrfit:%d" % uid, 3600)
    if c is not None:
        return c or None
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    pts = []
    for r in db.q("SELECT s.activity_id, s.summary FROM activity_streams s JOIN activities a ON a.id=s.activity_id "
                  "WHERE s.user_id=? AND s.status='ok' AND a.sport='run' AND a.duplicate_of IS NULL AND a.date>=?", (uid, since)):
        try:
            if (json.loads(r["summary"] or "{}").get("temp_med") or 0) > 25:
                continue
        except ValueError:
            continue
        cols, _ = streams.load(uid, r["activity_id"])
        if not cols or not cols.get("v") or not cols.get("hr"):
            continue
        t = cols["t"]
        for s in range(600, t[-1] - 300, 300):
            i, j = streams._idx(t, s, s + 300)
            v = [x for x in cols["v"][i:j] if x]
            h = [x for x in cols["hr"][i:j] if x]
            if len(v) > 200 and len(h) > 200:
                mv = sum(v) / len(v)
                sd = (sum((x - mv) ** 2 for x in v) / len(v)) ** 0.5
                if mv > 1.8 and sd / mv < 0.06:
                    pts.append((mv, sum(h) / len(h)))
    res = None
    if len(pts) >= 15:
        mx = sum(p[0] for p in pts) / len(pts)
        my = sum(p[1] for p in pts) / len(pts)
        sxx = sum((x - mx) ** 2 for x, _ in pts)
        if sxx > 0:
            b = sum((x - mx) * (y - my) for x, y in pts) / sxx
            a = my - b * mx
            sd = (sum((y - a - b * x) ** 2 for x, y in pts) / len(pts)) ** 0.5
            res = {"a": round(a, 2), "b": round(b, 2), "n": len(pts), "sd": round(sd, 1)}
    db.cache_put("hrfit:%d" % uid, res or {})
    return res


def resting_hr(uid):
    """(vilopuls, källa) från klockans dagliga värden, annars den vilopuls klockan själv använder."""
    since = (dt.date.today() - dt.timedelta(days=14)).isoformat()
    v = sorted(r["resting_hr"] for r in db.q("SELECT resting_hr FROM daily_health WHERE user_id=? AND date>=? AND resting_hr>0", (uid, since)))
    if v:
        return float(v[len(v) // 2]), "median av klockans vilopuls senaste 14 dagarna"
    g = db.get(uid, "garmin_hr_zones")
    r = analysis.deep_find(g, ["restingHeartRateUsed"]) if g else None
    if r and 30 < float(r) < 100:
        return float(r), "vilopulsen som Garmin räknar fram automatiskt"
    return None, None
