"""Kör med:  python3 -m tests.test_core   (från projektmappen). Använder en tillfällig databas."""
import datetime as dt
import json
import os
import sys
import tempfile

os.environ["PT_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import analysis, db, fit, planner, weather  # noqa: E402
from server.connectors import fileimport  # noqa: E402

UID = 1
TODAY = dt.date.today()
MON = planner.monday_of(TODAY)


def fake_weather(tmax, tmin, snow=0.0):
    p = db.profile(UID)
    fc = {(TODAY + dt.timedelta(days=i - 7)).isoformat(): {"tmax": tmax, "tmin": tmin, "wind": 15, "precip": 0.5, "snow": snow}
          for i in range(40)}
    db.cache_put("wx:%.2f,%.2f" % (p["lat"], p["lon"]), fc)


def seed():
    """8 veckor: löpning tis/tors/sön (8, 6, 12 km), styrka mån/fre, cykel lör."""
    n = 0
    for w in range(1, 9):
        ws = MON - dt.timedelta(weeks=w)
        for wd, sport, km, mins, hr in ((1, "running", 8, 46, 150), (3, "running", 6, 36, 142), (6, "running", 12, 72, 140),
                                         (0, "strength_training", 0, 50, 110), (4, "strength_training", 0, 50, 112),
                                         (5, "cycling", 35, 90, 128)):
            d = dt.datetime.combine(ws + dt.timedelta(days=wd), dt.time(17, 30))
            n += 1
            analysis.add_activity(UID, "test", n, sport, None, d.timestamp(), mins * 60, km * 1000 or None, hr, 185, None, None, None, d)


def week_sessions(ws=MON):
    return db.q("SELECT * FROM plan_sessions WHERE user_id=1 AND date>=? AND date<=? AND status='planned' ORDER BY date",
                (ws.isoformat(), (ws + dt.timedelta(days=6)).isoformat()))


def check_rules(sess, ws, label):
    l30 = analysis.longest_run_km(UID, 30)
    hard = {s["date"] for s in sess if s["hard"]}
    for s in sess:
        d = dt.date.fromisoformat(s["date"])
        if s["sport"] == "run" and s["distance_km"] and l30 and s["kind"] != "race":
            assert s["distance_km"] <= l30 * 1.1 + 0.05, "%s: %s %.1f km bryter 110 %%-spärren (%.1f)" % (label, s["title"], s["distance_km"], l30)
        if s["hard"]:
            assert (d + dt.timedelta(days=1)).isoformat() not in hard, "%s: två hårda dagar i rad (%s)" % (label, s["date"])
        if s["kind"] == "strength_legs":
            assert (d + dt.timedelta(days=1)).isoformat() not in hard, "%s: tung benstyrka dagen före hårt pass" % label
    groups = {}
    for s in sess:
        groups.setdefault(s["date"], set()).update(analysis.KIND_GROUPS.get(s["kind"], set()))
    for day, g in groups.items():
        nxt = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()
        assert not g & groups.get(nxt, set()), "%s: samma muskelgrupp två dagar i rad (%s)" % (label, day)
    per_day = {}
    for s in sess:
        per_day.setdefault(s["date"], []).append(s)
    assert all(len(v) <= 2 for v in per_day.values()), "%s: fler än två pass samma dag" % label
    assert sum(1 for s in sess if s["kind"] == "quality") <= 2, "%s: fler än två kvalitetspass" % label


def show(sess, summ):
    print("   fas: %s, mål %.1f h, %.1f km löpning" % (summ["phase_name"], summ["hours_target"], summ["run_km_target"]))
    for s in sess:
        print("   %s %-9s %-28s %3d min %s" % (s["date"][5:], analysis.WEEKDAYS[dt.date.fromisoformat(s["date"]).weekday()],
                                               s["title"], s["duration_min"], ("%.1f km" % s["distance_km"]) if s["distance_km"] else ""))
    for r in summ["reasons"]:
        print("   - " + r)


def main():
    db.init()
    db.run("DELETE FROM goals")            # startmålet från seed.json skulle krocka med testets eget lopp
    # --- filformat ---
    t0 = dt.datetime(2026, 11, 1, 9, 0, tzinfo=dt.timezone.utc).timestamp()
    it = fit.parse(fit.encode_session(1, t0, 3000, 10000, 148, 171))[0]
    assert it["sport"] == "run" and abs(it["duration_s"] - 3000) < 1 and abs(it["distance_m"] - 10000) < 1 and it["avg_hr"] == 148
    assert abs(it["start_utc"] - t0) < 1
    gpx = ("<gpx xmlns='http://www.topografix.com/GPX/1/1'><trk><type>running</type><trkseg>"
           "<trkpt lat='59.32' lon='18.05'><time>2026-10-01T06:00:00Z</time></trkpt>"
           "<trkpt lat='59.33' lon='18.05'><time>2026-10-01T06:06:00.000Z</time></trkpt></trkseg></trk></gpx>").encode()
    g = fileimport.parse_gpx(gpx)[0]
    assert 1050 < g["distance_m"] < 1180 and g["duration_s"] == 360, g
    tcx = ("<TrainingCenterDatabase><Activities><Activity Sport='Biking'><Lap StartTime='2026-10-02T06:00:00Z'>"
           "<TotalTimeSeconds>1800</TotalTimeSeconds><DistanceMeters>15000</DistanceMeters>"
           "<AverageHeartRateBpm><Value>130</Value></AverageHeartRateBpm></Lap></Activity></Activities></TrainingCenterDatabase>").encode()
    t = fileimport.parse_tcx(tcx)[0]
    assert t["distance_m"] == 15000 and t["avg_hr"] == 130
    print("ok  filformat (FIT, GPX, TCX)")

    # --- passbedömning: intervaller med vila är hårda trots låg snittpuls ---
    iv = analysis.assess("run", 3272, 155, 170, {"trainingEffectLabel": "VO2MAX", "hrTimeInZone_4": 700, "lapCount": 13})
    assert iv["hard"] == 1 and iv["structure"] == "intervaller" and iv["intensity"] == "Z3", iv
    ez = analysis.assess("run", 4020, 140, 170, {"trainingEffectLabel": "AEROBIC_BASE"})
    assert ez["hard"] == 0 and ez["intensity"] == "Z1", ez
    grey = analysis.assess("run", 2400, 157, 170, {})
    assert grey["intensity"] == "Z2" and grey["hard"] == 0, grey
    hist = dict([(130, 1500)] + [(175, 900)])
    z = analysis.zones_from_hist(hist, 170)
    assert analysis.assess("run", 2400, 147, 170, {}, z)["hard"] == 1
    from server import fitness
    assert abs(fitness.t_pace_from(5, 1497) - 314.5) < 2
    print("ok  passbedömning och tröskelfart")

    # --- utan historik ---
    fake_weather(3, -2)
    db.run("INSERT INTO goals(user_id,title,kind,date,distance_km,is_primary) VALUES(1,'Halvmaraton','lopp',?,21.1,1)",
           ((TODAY + dt.timedelta(weeks=27)).isoformat(),))
    summ = planner.build_week(UID, MON + dt.timedelta(days=7), TODAY)
    s = week_sessions(MON + dt.timedelta(days=7))
    assert s and max(x["distance_km"] or 0 for x in s if x["sport"] == "run") <= 12
    check_rules(s, MON, "utan historik")
    print("ok  vecka utan historik (%d pass)" % len(s))
    show(s, summ)

    # --- med historik, vinter ---
    seed()
    assert db.one("SELECT COUNT(*) n FROM activities")["n"] == 48
    assert analysis.add_activity(UID, "annan", "x", "running", None, db.one("SELECT start_utc s FROM activities LIMIT 1")["s"] + 60, 46 * 60) is None
    pat = analysis.patterns(UID)
    assert pat["enough"] and pat["long_run_day"] == 6 and pat["by_sport"]["run"]["per_week"] >= 2.5, pat
    assert set(pat["usual_days"]) == {0, 1, 3, 4, 5, 6}, pat["usual_days"]
    nxt = MON + dt.timedelta(days=7)
    summ = planner.build_week(UID, nxt, TODAY)
    s = week_sessions(nxt)
    check_rules(s, nxt, "vinter")
    assert not any(x["sport"] == "ride" for x in s), "cykling ute trots kyla"
    lr = next(x for x in s if x["kind"] == "long")
    assert dt.date.fromisoformat(lr["date"]).weekday() == 6 and lr["distance_km"] <= 13.2
    assert not any(dt.date.fromisoformat(x["date"]).weekday() == 2 for x in s), "pass lagt på användarens vilodag (onsdag)"
    print("ok  vintervecka följer mönster och regler (%d pass)" % len(s))
    show(s, summ)

    # --- sommarväder ger cykling ---
    fake_weather(19, 10)
    summ = planner.build_week(UID, nxt, TODAY)
    s = week_sessions(nxt)
    check_rules(s, nxt, "sommar")
    assert any(x["sport"] == "ride" for x in s), "ingen cykling trots bra väder"
    print("ok  varmt väder ger cykelpass")

    # --- känning nivå 2 ---
    db.run("INSERT INTO notes(user_id,ts,kind,text,body_part,severity,active_until) VALUES(1,0,'injury','ont i vaden','vänster vad',2,?)",
           ((TODAY + dt.timedelta(days=20)).isoformat(),))
    summ = planner.build_week(UID, nxt, TODAY)
    s = week_sessions(nxt)
    assert not any(x["kind"] in ("quality", "strength_legs") for x in s), "hårda pass trots känning"
    print("ok  känning tar bort hårda löppass och benstyrka")
    db.run("UPDATE notes SET severity=3")
    planner.build_week(UID, nxt, TODAY)
    assert not any(x["sport"] == "run" for x in week_sessions(nxt)), "löpning trots smärta nivå 3"
    print("ok  smärta nivå 3 ger ingen löpning")
    db.run("DELETE FROM notes")

    # --- låg HRV ---
    for i in range(30):
        db.run("INSERT OR REPLACE INTO daily_health(user_id,date,hrv_ms,sleep_s) VALUES(1,?,?,?)",
               ((TODAY - dt.timedelta(days=i)).isoformat(), 40 if i < 7 else 60, 7.5 * 3600))
    assert analysis.health_trend(UID)["hrv_low"]
    db.run("DELETE FROM daily_health")

    # --- faser fram till loppet ---
    race = TODAY + dt.timedelta(weeks=27)
    seen = []
    for w in range(1, 28):
        ws = MON + dt.timedelta(weeks=w)
        ph, wtr, deload = planner.phase_for(planner.primary_goal(UID, ws), ws)
        seen.append(ph)
    assert seen[-1] == "tavling" and seen[-2] == "formtoppning" and "specifik" in seen and "uppbyggnad" in seen and seen[0] == "grund", seen
    rw = planner.monday_of(race)
    summ = planner.build_week(UID, rw, TODAY)
    s = week_sessions(rw)
    r = [x for x in s if x["kind"] == "race"]
    assert len(r) == 1 and r[0]["date"] == race.isoformat()
    assert not any(x["date"] > race.isoformat() for x in s)
    assert not any(x["kind"].startswith("strength") for x in s)
    print("ok  faser och tävlingsvecka")
    show(s, summ)

    # --- omplanering mitt i veckan behåller gjorda pass ---
    planner.build_week(UID, MON, MON)
    before = week_sessions(MON)
    planner.build_week(UID, MON, TODAY, replan=True)
    after = week_sessions(MON)
    assert all(x["date"] >= TODAY.isoformat() for x in after)
    check_rules(after, MON, "omplanering")
    print("ok  omplanering (%d pass före, %d kvar från idag)" % (len(before), len(after)))

    # --- dynamiskt schema: missat intervallpass flyttas fram ---
    db.run("DELETE FROM goals")
    db.run("INSERT INTO goals(user_id,title,kind,date,distance_km,is_primary) VALUES(1,'Testlopp','lopp',?,21.1,1)",
           ((TODAY + dt.timedelta(weeks=12)).isoformat(),))
    fake_weather(3, -2)
    W = MON + dt.timedelta(days=7)
    db.run("DELETE FROM plan_sessions WHERE date>=?", (W.isoformat(),))
    planner.build_week(UID, W, W, replan=True)
    q = db.one("SELECT * FROM plan_sessions WHERE date>=? AND date<=? AND kind IN ('quality','test') ORDER BY date LIMIT 1",
               (W.isoformat(), (W + dt.timedelta(days=6)).isoformat()))
    assert q, "ingen kvalitetssession i veckan"
    qd = dt.date.fromisoformat(q["date"])
    vtoday = qd + dt.timedelta(days=1)
    wk = planner.monday_of(vtoday)
    planner.build_week(UID, wk, vtoday, replan=True)
    old_row = db.one("SELECT status, reason FROM plan_sessions WHERE id=?", (q["id"],))
    new_row = db.one("SELECT * FROM plan_sessions WHERE title=? AND date>=? AND status='planned'", (q["title"], vtoday.isoformat()))
    if new_row:
        assert old_row["status"] == "moved" and new_row["pinned"] == 1, (old_row, new_row)
        assert json.loads(new_row["detail"] or "{}").get("carried_from") == (json.loads(q["detail"] or "{}").get("carried_from") or q["date"]), (q["date"], q["title"], new_row["date"], (new_row["detail"] or "")[-80:])
        nd = dt.date.fromisoformat(new_row["date"])
        hard_near = db.q("SELECT date FROM plan_sessions WHERE hard=1 AND status='planned' AND id!=? AND date IN (?,?)",
                         (new_row["id"], (nd - dt.timedelta(days=1)).isoformat(), (nd + dt.timedelta(days=1)).isoformat()))
        assert not hard_near, "flyttat pass hamnade intill ett annat hårt pass"
        print("ok  missat %s %s flyttat till %s" % (q["title"].lower(), q["date"][5:], new_row["date"][5:]))
        # samma sak en dag senare: passet ska ligga kvar och inte dubbleras
        planner.build_week(UID, wk, vtoday, replan=True)
        n = db.one("SELECT COUNT(*) n FROM plan_sessions WHERE title=? AND date>=? AND status='planned'", (q["title"], vtoday.isoformat()))["n"]
        assert n == 1, "flyttat pass dubblerat"
    else:
        assert old_row["status"] == "missed", old_row       # fick inte plats i veckan: tas nästa vecka
        nw = wk + dt.timedelta(days=7)
        planner.build_week(UID, nw, nw, replan=True)
        assert db.one("SELECT status FROM plan_sessions WHERE id=?", (q["id"],))["status"] == "moved"
        print("ok  missat %s %s flyttat till nästa vecka" % (q["title"].lower(), q["date"][5:]))
    # ett annat hårt löppass efter det missade räknas som ersättning
    db.run("DELETE FROM plan_sessions WHERE date>=?", (W.isoformat(),))
    planner.build_week(UID, W, W, replan=True)
    q = db.one("SELECT * FROM plan_sessions WHERE date>=? AND kind IN ('quality','test') ORDER BY date LIMIT 1", (W.isoformat(),))
    qd = dt.date.fromisoformat(q["date"])
    db.run("UPDATE plan_sessions SET status='missed' WHERE id=?", (q["id"],))
    raw = {"hrTimeInZone_1": 300, "hrTimeInZone_2": 600, "hrTimeInZone_3": 300, "hrTimeInZone_4": 900, "hrTimeInZone_5": 300, "trainingEffectLabel": "VO2MAX"}
    t0 = dt.datetime.combine(qd + dt.timedelta(days=1), dt.time(18, 0))
    analysis.add_activity(UID, "test", "komp", "running", "Egna intervaller", t0.timestamp(), 2400, 7000, 160, 190, None, None, raw, t0)
    assert analysis.owed_key_session(UID, qd + dt.timedelta(days=2)) is None, "ersatt pass räknades ändå som skuld"
    db.run("DELETE FROM activities WHERE source_id='komp'")
    print("ok  eget hårt pass efter ett missat räknas som ersättning")

    # --- inplanerat benpass på söndagen före veckan: inga ben på måndagen ---
    db.run("DELETE FROM plan_sessions WHERE date>=?", ((W - dt.timedelta(days=1)).isoformat(),))
    sun = (W - dt.timedelta(days=1)).isoformat()
    db.run("INSERT INTO plan_sessions(user_id,date,sport,kind,title,hard,status,pinned) VALUES(1,?,'strength','strength_legs','Styrka ben',0,'planned',1)", (sun,))
    planner.build_week(UID, W, W - dt.timedelta(days=2), replan=True)       # veckan läggs på lördagen, före söndagens pass
    mon_legs = db.q("SELECT id FROM plan_sessions WHERE date=? AND kind='strength_legs' AND status='planned'", (W.isoformat(),))
    assert not mon_legs, "benstyrka på måndag dagen efter inplanerat benpass på söndag"
    wk_s = week_sessions(W)
    for a in wk_s:
        for b in wk_s:
            if (dt.date.fromisoformat(b["date"]) - dt.date.fromisoformat(a["date"])).days == 1:
                assert not analysis.KIND_GROUPS.get(a["kind"], set()) & analysis.KIND_GROUPS.get(b["kind"], set()), \
                    "samma muskelgrupp två dagar i rad (%s)" % a["date"]
    db.run("DELETE FROM plan_sessions WHERE date=?", (sun,))
    print("ok  inplanerat benpass på söndagen ger inga ben på måndagen")

    # --- löpband vid halka, vilodagar efter belastning ---
    fake_weather(-1, -6, snow=3.0)
    db.run("DELETE FROM plan_sessions WHERE date>=?", (W.isoformat(),))
    planner.build_week(UID, W, W, replan=True)
    s = week_sessions(W)
    hard = [x for x in s if x["sport"] == "run" and x["kind"] in ("quality", "test")]
    assert hard and all("Löpband" in (x["reason"] or "") and json.loads(x["detail"]).get("where") == "Löpband" for x in hard), [x["reason"] for x in hard]
    used = {x["date"] for x in s}
    rest = 7 - len(used)
    summ = json.loads(db.one("SELECT summary FROM plan_weeks WHERE week_start=?", (W.isoformat(),))["summary"])
    assert rest <= max(2, summ["rest_target"]), "för många vilodagar (%d, mål %d)" % (rest, summ["rest_target"])
    print("ok  halka ger löpband för kvalitetspass; %d vilodag(ar), mål %d" % (rest, summ["rest_target"]))

    # --- vindavkylning ---
    assert weather.wind_chill(-5, 30) < -11 and weather.wind_chill(15, 30) == 15
    print("\nAlla kontroller gick igenom.")


if __name__ == "__main__":
    main()
