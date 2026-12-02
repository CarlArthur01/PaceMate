"""Sekunddata, varv och coachens passdata. Kör med:  python3 -m tests.test_streams   (från projektmappen)."""
import datetime as dt
import io
import json
import os
import struct
import sys
import tempfile
import zipfile

os.environ["PT_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from server import agent, analysis, db, fit, streams  # noqa: E402
from server.connectors import fileimport, garmin, wahoo  # noqa: E402

UID = 1
E = fit.FIT_EPOCH


def _def(local, gnum, fields):
    b = bytes([0x40 | local, 0, 0]) + struct.pack("<H", gnum) + bytes([len(fields)])
    for num, size, bt in fields:
        b += bytes([num, size, bt])
    return b


REC_F = [(253, 4, 0x86), (3, 1, 0x02), (4, 1, 0x02), (73, 4, 0x86), (5, 4, 0x86), (78, 4, 0x86)]
REC_C = [(3, 1, 0x02), (4, 1, 0x02), (73, 4, 0x86), (5, 4, 0x86), (78, 4, 0x86)]    # utan tidsstämpel
LAP_F = [(253, 4, 0x86), (2, 4, 0x86), (7, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86), (15, 1, 0x02), (16, 1, 0x02),
         (23, 1, 0x00), (24, 1, 0x00)]
SES_F = [(253, 4, 0x86), (2, 4, 0x86), (8, 4, 0x86), (9, 4, 0x86), (5, 1, 0x00), (16, 1, 0x02), (17, 1, 0x02)]


def encode(start, plan, laps=True):
    """plan: lista av (sekunder, fart m/s, puls från, puls till, intensitet). Var tredje sekund komprimerad tidsstämpel."""
    st = int(start - E)
    body = _def(0, 20, REC_F) + _def(2, 20, REC_C) + _def(1, 19, LAP_F) + _def(3, 18, SES_F)
    t, dist, out_laps, hrs = 0, 0.0, [], []
    for secs, v, h0, h1, inten in plan:
        lap_t, lap_d, lh = t, dist, []
        for i in range(secs):
            hr = int(round(h0 + (h1 - h0) * min(1.0, i / 40.0)))      # pulsen når nivån efter 40 s
            ts = st + t
            vals = (hr, 88, int(v * 1000), int(dist * 100), int((60 + 500) * 5))
            if t % 3 == 1:
                body += bytes([0x80 | (2 << 5) | (ts & 0x1F)]) + struct.pack("<BBIII", *vals)
            else:
                body += bytes([0x00]) + struct.pack("<IBBIII", ts, *vals)
            lh.append(hr)
            hrs.append(hr)
            dist += v
            t += 1
        out_laps.append((st + lap_t, secs, dist - lap_d, round(sum(lh) / len(lh)), max(lh), inten))
    if laps:
        for ls, secs, d, ah, mh, inten in out_laps:
            body += bytes([0x01]) + struct.pack("<IIIIIBBBB", ls + secs, ls, secs * 1000, secs * 1000, int(d * 100), ah, mh, inten, 0)
    body += bytes([0x03]) + struct.pack("<IIIIBBB", st + t, st, t * 1000, int(dist * 100), 1, round(sum(hrs) / len(hrs)), max(hrs))
    head = bytes([12, 0x10]) + struct.pack("<HI", 100, len(body)) + b".FIT"
    return head + body + b"\x00\x00", t, dist


INTERVALS = [(600, 3.0, 125, 140, 2)] + [(180, 4.3, 150, 172, 0), (120, 2.2, 165, 135, 1)] * 5 + [(300, 2.9, 140, 138, 3)]
STEADY = [(2700, 3.1, 140, 140, 0)]


def zipped(data):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("123_ACTIVITY.fit", data)
    return b.getvalue()


def add(name, start, secs, dist, source="garmin", sid=None):
    return analysis.add_activity(UID, source, sid or name, "running", name, start, secs, dist, 150, 175, None, None,
                                 {"activityId": sid or name}, dt.datetime.fromtimestamp(start))


def main():
    db.init()
    now = dt.datetime.combine(dt.date.today() - dt.timedelta(days=1), dt.time(17, 0)).timestamp()

    # --- FIT-läsaren ---
    data, secs, dist = encode(now, INTERVALS)
    P = fit.parse_full(data)
    ts = [r["t"] for r in P["records"]]
    assert len(ts) == secs and ts == sorted(ts) and ts[-1] - ts[0] == secs - 1, "komprimerade tidsstämplar fel"
    assert abs(P["records"][700]["v"] - 4.3) < 0.01 and P["records"][700]["cad"] == 88 and abs(P["records"][5]["alt"] - 60) < 0.1
    assert len(P["laps"]) == 12 and P["laps"][1]["intensity"] == 0 and P["laps"][2]["intensity"] == 1
    S = fit.parse(data)
    assert len(S) == 1 and S[0]["sport"] == "run" and abs(S[0]["duration_s"] - secs) < 1 and S[0].get("hr_hist")
    print("ok  FIT: %d datapunkter med komprimerade tidsstämplar, %d varv" % (len(ts), len(P["laps"])))

    # --- intervallpass med klockans varv ---
    aid = add("Intervaller", now, secs, dist, sid="1001")
    summ = streams.store(UID, aid, zipped(data))
    w = summ["work"]
    assert summ["work_source"].startswith("varv") and len(w) == 5, (summ["work_source"], len(w))
    assert all(abs(x["v"] - 4.3) < 0.05 and x["hr_max"] >= 170 and x["hr_drop60"] >= 15 for x in w), w[0]
    assert all(170 <= x["cad"] <= 180 for x in w), "löpkadens ska vara steg per minut"
    assert w[0]["hr_start"] < w[0]["hr_end"] and 25 <= w[0]["hr_peak_s"] <= 45, w[0]
    b = streams.brief(UID, aid)
    assert "5 arbetsdelar" in b and "3:00" in b and "3:5" in b, b      # 4,3 m/s = 3:53/km
    txt = streams.detail_text(UID, aid)
    assert "Varv" in txt and "pulsfall 60 s efter" in txt and txt.count("\n  ") >= 17, txt[:400]
    assert os.path.isfile(os.path.join(streams.FIT_DIR, "%d.fit" % aid))
    print("ok  intervaller från varv:", b)

    # --- samma pass utan strukturerade varv: fartökningarna hittas ---
    data2, secs2, dist2 = encode(now - 86400 * 3, INTERVALS, laps=False)
    aid2 = add("Fartlek", now - 86400 * 3, secs2, dist2, sid="1002")
    s2 = streams.store(UID, aid2, data2)
    assert s2["work_source"].startswith("fart") and len(s2["work"]) == 5, len(s2["work"])
    assert all(150 <= x["dur"] <= 210 for x in s2["work"]), [x["dur"] for x in s2["work"]]
    print("ok  utan varv hittas 5 fartökningar (%s s)" % ", ".join(str(x["dur"]) for x in s2["work"]))

    # --- jämnt pass: pulsdrift ---
    data3, secs3, dist3 = encode(now - 86400 * 5, STEADY)
    aid3 = add("Distans", now - 86400 * 5, secs3, dist3, sid="1003")
    s3 = streams.store(UID, aid3, data3)
    assert not s3["work"] and s3.get("decoupling_pct") is not None and abs(s3["decoupling_pct"]) < 1
    assert "jämnt pass" in streams.brief(UID, aid3)
    print("ok  jämnt pass:", streams.brief(UID, aid3))

    # --- zoom och begäran från coachen ---
    win = streams.window(UID, aid, 600, 900, 1)
    assert win.count(";") == 299 and "3:53" in win, win[:200]
    big = streams.window(UID, aid, 0, None, 1)
    assert big.count(";") + 1 <= streams.MAX_ROWS
    nt = streams.need_text(UID, [{"pass": aid}, {"pass": aid, "from_s": 600, "to_s": 660, "step_s": 5}, {"pass": 99999}])
    assert "PASS %d:" % aid in nt and "var 5 s" in nt and "finns inte" in nt
    print("ok  zoom: 300 rader för 5 min sekunddata, hela passet begränsas till %d rader" % streams.MAX_ROWS)

    # --- Garmin: nedladdning, ingen fil, nyckelfel ---
    calls = []

    def fake_get(uid, path, params=None, raw=False):
        calls.append(path)
        sid = path.rsplit("/", 1)[-1]
        if sid == "2001":
            return zipped(encode(now - 86400 * 7, INTERVALS)[0])
        raise garmin.ApiError("finns inte", 404)
    old_get = garmin._get
    garmin._get = fake_get
    a4 = add("Ny Garmin", now - 86400 * 7, secs, dist, sid="2001")
    a5 = add("Manuellt pass", now - 86400 * 9, 1800, 5000, sid="2002")
    r = streams.fetch_missing(UID, {"garmin": garmin}, limit=10, pause=0)
    garmin._get = old_get
    assert r["ok"] == 1 and r["none"] == 1, r
    assert "/download-service/files/activity/2001" in calls
    assert streams.summary(UID, a4) and db.one("SELECT status FROM activity_streams WHERE activity_id=?", (a5,))["status"] == "none"
    assert streams.fetch_missing(UID, {"garmin": garmin}, limit=10, pause=0)["ok"] == 0, "redan hämtade pass hämtades igen"
    print("ok  Garmin: FIT hämtas via download-service, pass utan fil markeras och försöks inte igen")

    # --- dubblett: Wahoo-passet når Garmin-passets sekunddata ---
    d6 = analysis.add_activity(UID, "wahoo", "w-dup", "running", "Dubblett", now + 60, secs, dist, 150, 175, None, None, {})
    dup = db.one("SELECT id FROM activities WHERE source_id='w-dup'")
    assert d6 is None and streams.summary(UID, dup["id"]), "dubbletten hittar inte sekunddatan"
    print("ok  dubblett från en annan källa använder samma sekunddata")

    # --- Wahoo: listan saknar sammanfattning, detaljer och FIT-länk hämtas ---
    db.put(UID, "wahoo_token", {"access": "x", "refresh": "y", "exp": 9e12})
    start = dt.datetime.utcfromtimestamp(now - 86400 * 11).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    wdata = encode(now - 86400 * 11, STEADY)[0]
    seen = []

    def fake_http(url, data=None, headers=None, timeout=30, raw=False):
        seen.append(url)
        if raw:
            return wdata
        if "/v1/workouts?" in url:
            return {"workouts": [{"id": 77, "starts": start, "minutes": 45, "name": "Cykel", "workout_type_id": 0,
                                  "workout_summary": None}]}
        if url.endswith("/v1/workouts/77"):
            return {"workout_summary": {"duration_active_accum": "2700.0", "distance_accum": "25000.0", "heart_rate_avg": "140.0",
                                        "file": {"url": "https://cdn.wahooligan.com/x.fit"}}}
        raise AssertionError(url)
    old_http = wahoo._http
    wahoo._http = fake_http
    res = wahoo.sync(UID)
    wa = db.one("SELECT * FROM activities WHERE source='wahoo' AND source_id='77'")
    assert res["new"] == 1 and wa["distance_m"] == 25000 and wa["avg_hr"] == 140, (res, dict(wa or {}))
    assert json.loads(wa["raw"])["fit_url"].endswith("x.fit")
    r = streams.fetch_missing(UID, {"wahoo": wahoo}, limit=10, pause=0)
    n_detail = sum(1 for u in seen if u.endswith("/v1/workouts/77"))
    res2 = wahoo.sync(UID)
    wahoo._http = old_http
    assert r["ok"] == 1 and streams.summary(UID, wa["id"]) and n_detail == 1, (r, n_detail)
    assert sum(1 for u in seen if u.endswith("/v1/workouts/77")) == 1, "kända pass ska inte hämtas igen"
    print("ok  Wahoo: sammanfattning och FIT-länk från passdetaljerna, FIT laddas ner (buggen med tomma värden rättad)")

    # --- filimport sparar också sekunddata ---
    fdata = encode(now - 86400 * 13, INTERVALS)[0]
    n, _ = fileimport.import_bytes(UID, "pass.fit", fdata)
    fa = db.one("SELECT id FROM activities WHERE source='fil'")
    assert n == 1 and len(streams.summary(UID, fa["id"])["work"]) == 5
    print("ok  filimport av FIT sparar sekunddata och varv")

    # --- coachen: kort rad i läget, begär passdata, får den i nästa anrop ---
    db.run("UPDATE activities SET date=? WHERE id=?", (dt.date.today().isoformat(), aid))
    ctx = agent.context(UID)
    assert "[pass %d]" % aid in ctx and "5 arbetsdelar" in ctx, ctx[-800:]
    prompts = []
    answers = [json.dumps({"need": [{"pass": aid}]}),
               json.dumps({"need": [{"pass": aid, "from_s": 780, "to_s": 900, "step_s": 5}]}),
               json.dumps({"reply": "Pulsen föll 30 slag på en minut."})]

    def fake_call(uid, prompt, trigger, system=None):
        prompts.append(prompt)
        return answers[len(prompts) - 1], None
    old_call = agent.call
    agent.call = fake_call
    out = agent.chat(UID, "Hur gick intervallerna igår?")
    agent.call = old_call
    assert out.get("reply", "").startswith("Pulsen") and len(prompts) == 3, out
    assert "PASSDATA DU BAD OM" in prompts[1] and "Arbetsdelar" in prompts[1] and "var 5 s" in prompts[2]
    assert "Svara nu användaren med reply." in prompts[2] and "en gång till" not in prompts[2]
    print("ok  coachen ser en rad per pass, ber om varv och sedan sekunddata, och svarar efter högst två rundor")

    # --- tröskeltest ur sekunddata: uppvärmning, 30 min test, nedvarvning ---
    from server import fitness
    test_plan = [(600, 2.8, 130, 145, 2), (600, 3.30, 158, 158, 0), (1200, 3.50, 170, 172, 0), (600, 2.6, 140, 135, 3)]
    tdata, tsecs, tdist = encode(now - 86400 * 2, test_plan)
    ta = add("Test", now - 86400 * 2, tsecs, tdist, sid="3001")
    streams.store(UID, ta, tdata)
    sid = db.run("INSERT INTO plan_sessions(user_id,date,sport,kind,title,status,activity_id) VALUES(1,?,?,?,?,?,?)",
                 (dt.date.fromtimestamp(now - 86400 * 2).isoformat(), "run", "test", "Tröskeltest 30 min", "done", ta))
    db.put(UID, "profile", dict(db.get(UID, "profile", {}) or {}, max_hr=203))
    db.put(UID, "garmin_hr_zones", [{"maxHeartRateUsed": 203, "restingHeartRateUsed": 50}])
    assert fitness.record_tests(UID)
    T = db.get(UID, "threshold_test")
    assert T["start_s"] == 600 and T["end_s"] == 2400 and 170 <= T["lthr"] <= 172, T
    assert abs(T["pace_s"] - 1800 / (600 * 3.30 + 1200 * 3.50) * 1000) < 1.5, T
    A = fitness.anchors(UID)
    assert A["lthr"] == T["lthr"] and "tröskeltestet" in A["lthr_source"] and A["t_pace"] > T["pace_s"], (A["lthr_source"], A["t_pace"])
    assert A["hrmax"] != 203 and A["hr_rest"] == 50 and A.get("lthr_pct_hrr"), (A["hrmax"], A["hr_rest"])
    assert "203" not in json.dumps(db.get(UID, "profile")), "Garmins standardmaxpuls ska bort ur profilen"
    print("ok  tröskeltest: snabbaste 30 min hittas i passet, tröskelpuls %d (sista 20 min), tröskelfart %s, maxpuls %d från datan, vilopuls 50"
          % (A["lthr"], fitness.fmt(A["t_pace"]), A["hrmax"]))
    # två vanliga pass där du håller högre puls i 20 min än i testet: tröskelpulsen höjs, testet är inte facit
    for k in range(2):
        hd, hs, hdist = encode(now - 86400 * (20 + k), [(600, 2.9, 135, 150, 0), (1500, 3.55, 177, 178, 0), (300, 2.7, 150, 140, 0)])
        streams.store(UID, add("Hårt %d" % k, now - 86400 * (20 + k), hs, hdist, sid="h%d" % k), hd)
    A = fitness.anchors(UID)
    assert A["lthr"] >= 177 and any("höjd från testets" in n for n in A["notes"]), (A["lthr"], A["notes"])
    print("ok  tröskelpulsen räknas om ur alla pass: höjs till %d när du hållit mer i 20 min än i testet" % A["lthr"])
    ctx = agent.context(UID)
    assert "Fysiologi" in ctx and "planerat pass" not in ctx and "Senaste tröskeltest" in ctx
    db.run("DELETE FROM plan_sessions WHERE id=?", (sid,))

    # --- styrkepass: typ från klockans övningsdata, överkropp ersätter aldrig ben ---
    assert fit.strength_split([{"category": 28}] * 3 + [{"category": 8}] * 4)["kind"] == "legs"
    assert fit.strength_split([{"category": 0}] * 6 + [{"category": 28}] * 2)["kind"] == "upper"
    assert fit.strength_split([{"category": 65534}] * 10)["kind"] is None
    sa = analysis.add_activity(UID, "test", "st1", "strength_training", "Styrka", now - 3600, 3600, None, 110, 140, None, None, {})
    assert analysis.strength_kind(UID, sa, "strength_legs") == "strength_legs"      # ingen data: planen gäller
    assert analysis.strength_kind(UID, sa) == "strength_other"                       # oplanerat och okänt: räknas inte som ben
    db.put(UID, "strength_kinds", {str(sa): "upper"})
    assert analysis.strength_kind(UID, sa, "strength_legs") == "strength_upper"     # din rättelse går före
    print("ok  styrkepass: ben/överkropp från klockans övningsdata, rättelse från dig går före")

    # --- omläsning från arkivet ---
    assert streams.reingest_all(UID) >= 5
    print("ok  sparade FIT-filer kan läsas om utan nya nedladdningar")
    print("\nAlla kontroller gick igenom.")


if __name__ == "__main__":
    main()
