"""HTTP-server och API. Bara Pythons standardbibliotek, inga installationer krävs."""
import datetime as dt
import json
import mimetypes
import os
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import agent, analysis, db, fitness, insights, planner, streams, weather
from .connectors import fileimport, garmin, wahoo

WEB = os.path.join(db.ROOT, "web")
HOST = os.environ.get("PT_HOST", "127.0.0.1")
PORT = int(os.environ.get("PT_PORT", "8765"))
PLAN_VERSION = 4
UID = 1                      # en användare lokalt; alla tabeller har user_id för fler senare
CONNECTORS = {"garmin": garmin, "wahoo": wahoo}
sync_lock = threading.Lock()


class Bad(Exception):
    pass


def redirect_uri():
    return "http://localhost:%d/api/wahoo/callback" % PORT


def connected(cid):
    if cid == "garmin":
        return bool((db.get(UID, "conn_garmin") or {}).get("api_key"))
    if cid == "wahoo":
        return bool(db.get(UID, "wahoo_token"))
    return False


def connections():
    out = []
    for cid, mod in CONNECTORS.items():
        info = dict(mod.INFO)
        info["guide"] = [g.replace("{redirect}", redirect_uri()) for g in info["guide"]]
        saved = db.get(UID, "conn_" + cid) or {}
        info["saved"] = {f["key"]: (("•" * 8 + str(saved[f["key"]])[-4:]) if f["secret"] else saved[f["key"]])
                         for f in info["fields"] if saved.get(f["key"])}
        info["connected"] = connected(cid)
        info["last_sync"] = db.get(UID, cid + "_synced")
        info["last_result"] = db.get(UID, cid + "_result")
        n = db.one("SELECT COUNT(*) n FROM activities WHERE user_id=? AND source=?", (UID, cid))
        info["count"] = n["n"]
        out.append(info)
    return out


def after_change(replan=True):
    analysis.rematch(UID, (dt.date.today() - dt.timedelta(days=14)).isoformat())
    if fitness.record_tests(UID):
        analysis.reclassify_all(UID)
    if replan:
        planner.replan_current(UID)
        agent.clear_future(UID)


def sync_all(comment=True):
    """Synkar alla anslutna källor. Planerar om och låter coachen kommentera bara om nya pass kom in."""
    if not sync_lock.acquire(blocking=False):
        return {"busy": True}
    try:
        total, results = 0, {}
        for cid, mod in CONNECTORS.items():
            if not connected(cid):
                continue
            try:
                r = mod.sync(UID)
            except Exception as e:
                r = {"error": str(e) if isinstance(e, (garmin.ApiError, wahoo.ApiError)) else "Oväntat fel: %s" % e}
            r["ts"] = time.time()
            db.put(UID, cid + "_result", r)
            results[cid] = r
            total += r.get("new", 0)
        # sekunddata: nya pass hämtas direkt så att coachen ser dem, äldre fylls på i bakgrunden
        active = {c: m for c, m in CONNECTORS.items() if connected(c)}
        if active:
            try:
                results["streams"] = streams.fetch_missing(UID, active, limit=min(total, 10))
            except Exception as e:
                results["streams"] = {"error": str(e)[:200]}
            streams.backfill_async(UID, active)
        note = None
        pend = streams.pending(UID, list(active))
        if fitness.record_tests(UID) and not total:       # ett test vars sekunddata just kom in
            after_change()
        if total:
            after_change()
            if comment:
                note = agent.comment_new(UID, total)
        return {"new": total, "results": results, "coach": note, "streams_pending": pend if active else 0}
    finally:
        sync_lock.release()


def auto_sync_loop():
    while True:
        time.sleep(600)
        try:
            hours = float((db.get(UID, "agent") or {}).get("sync_hours", 3))
            last = max([db.get(UID, c + "_synced") or 0 for c in CONNECTORS] or [0])
            if hours > 0 and any(connected(c) for c in CONNECTORS) and time.time() - last > hours * 3600:
                sync_all()
        except Exception:
            traceback.print_exc()


# ---------- API ----------

def api_state(q, body):
    p = db.profile(UID)
    return {"profile": p, "max_hr": analysis.max_hr(UID),
            "goals": db.q("SELECT * FROM goals WHERE user_id=? ORDER BY date", (UID,)),
            "has_data": bool(db.one("SELECT 1 FROM activities WHERE user_id=? LIMIT 1", (UID,))),
            "connected": {c: connected(c) for c in CONNECTORS},
            "onboarded": bool(db.get(UID, "onboarded")), "agent": agent.status(UID)}


def api_week(q, body):
    start = dt.date.fromisoformat(q["start"]) if q.get("start") else dt.date.today()
    return planner.get_week(UID, planner.monday_of(start))


def api_replan(q, body):
    after_change()
    return {"ok": True}


def api_session(q, body, sid):
    s = db.one("SELECT * FROM plan_sessions WHERE id=? AND user_id=?", (sid, UID))
    if not s:
        raise Bad("Passet finns inte.")
    if body.get("status") in ("planned", "done", "skipped"):
        db.run("UPDATE plan_sessions SET status=? WHERE id=?", (body["status"], sid))
    if body.get("date"):
        d = dt.date.fromisoformat(body["date"]).isoformat()
        db.run("UPDATE plan_sessions SET date=?, status='planned', pinned=1, reason='Flyttat av dig.' WHERE id=?", (d, sid))
    return {"ok": True}


def api_today(q, body):
    return insights.today_payload(UID)


def api_analysis(q, body):
    return insights.analysis_payload(UID)


def api_activity(q, body, aid):
    a = insights.activity_view(UID, aid)
    if not a:
        raise Bad("Passet finns inte.")
    if a["sport"] == "strength":
        a["strength"] = analysis.strength_info(UID, aid)
    return a


def api_strength_kind(q, body, aid):
    """Du anger själv vilka muskelgrupper ett styrkepass tränade: legs, push, pull, core (flera går bra).
    Tom lista låter klockan avgöra igen."""
    if not db.one("SELECT 1 FROM activities WHERE id=? AND user_id=? AND sport='strength'", (aid, UID)):
        raise Bad("Passet finns inte eller är inget styrkepass.")
    groups = body.get("groups")
    if groups is None and body.get("kind"):
        groups = analysis._norm_groups(body["kind"])
    groups = [g for g in analysis.GROUPS if g in (groups or [])]
    sk = db.get(UID, "strength_kinds", {}) or {}
    if groups:
        sk[str(aid)] = groups
    else:
        sk.pop(str(aid), None)
    db.put(UID, "strength_kinds", sk)
    after_change()
    return analysis.strength_info(UID, aid)


def soreness_list():
    s = analysis.soreness(UID)
    return [{"group": g, "label": analysis.GROUP_LABELS[g], "until": s[g]} for g in analysis.GROUPS if g in s]


def api_soreness_get(q, body):
    return {"active": soreness_list(), "groups": [{"group": g, "label": analysis.GROUP_LABELS[g], "hint": analysis.GROUP_HINTS[g]} for g in analysis.GROUPS]}


def api_soreness(q, body):
    """Snabbval: träningsvärk i en muskelgrupp. Gäller i dag och i morgon (värken brukar släppa på 1–3 dygn).
    Tryck igen för att ta bort. Veckan planeras om direkt."""
    g = body.get("group")
    if g not in analysis.GROUPS:
        raise Bad("Okänd muskelgrupp.")
    today = dt.date.today()
    active = g in analysis.soreness(UID)
    if active and not body.get("on"):
        for n in analysis.active_notes(UID):
            if n["kind"] == "soreness" and n["body_part"] == g:
                db.run("UPDATE notes SET active_until=? WHERE id=?", ((today - dt.timedelta(days=1)).isoformat(), n["id"]))
            elif n["kind"] != "soreness" and g in analysis.soreness_groups_of_note(n):
                db.run("UPDATE notes SET active_until=? WHERE id=?", ((today - dt.timedelta(days=1)).isoformat(), n["id"]))
    else:
        days = max(1, min(4, int(body.get("days") or 2)))
        db.run("INSERT INTO notes(user_id,ts,kind,text,body_part,severity,active_until) VALUES(?,?,?,?,?,?,?)",
               (UID, time.time(), "soreness", "Träningsvärk: %s" % analysis.GROUP_LABELS[g].lower(), g, 1,
                (today + dt.timedelta(days=days - 1)).isoformat()))
    after_change()
    return {"active": soreness_list()}


def api_streams(q, body, aid):
    if not db.one("SELECT 1 FROM activities WHERE id=? AND user_id=?", (aid, UID)):
        raise Bad("Passet finns inte.")
    d = streams.payload(UID, aid)
    A = fitness.anchors(UID)
    d["zones"] = A.get("zones") or []
    return d


def api_session_get(q, body, sid):
    s = db.one("SELECT * FROM plan_sessions WHERE id=? AND user_id=?", (sid, UID))
    if not s:
        raise Bad("Passet finns inte.")
    return insights.session_view(UID, s)


def api_exlog(q, body):
    ex = str(body.get("exercise") or "")[:40]
    if not ex or not body.get("session_id"):
        raise Bad("Övning saknas.")
    w = body.get("weight")
    w = float(w) if w not in (None, "") else None
    if w is not None and not (0 <= w <= 600):
        raise Bad("Orimlig vikt.")
    db.run("DELETE FROM exercise_log WHERE user_id=? AND session_id=? AND exercise=?", (UID, int(body["session_id"]), ex))
    if w is not None or body.get("reps"):
        db.run("INSERT INTO exercise_log(user_id,date,session_id,exercise,weight,reps,ts) VALUES(?,?,?,?,?,?,?)",
               (UID, dt.date.today().isoformat(), int(body["session_id"]), ex, w, str(body.get("reps") or "")[:20], time.time()))
    return {"ok": True}


def api_activities(q, body):
    return db.q("SELECT id,source,sport,name,date,start_utc,duration_s,distance_m,avg_hr,max_hr,elev_m,avg_power,intensity,load,hard,structure,z1_s,z2_s,z3_s "
                "FROM activities WHERE user_id=? AND duplicate_of IS NULL ORDER BY start_utc DESC LIMIT ?", (UID, int(q.get("limit", 60))))


def api_insights(q, body):
    return {"patterns": analysis.patterns(UID, 8), "health": analysis.health_trend(UID),
            "longest_run_30d": analysis.longest_run_km(UID), "compliance": analysis.compliance(UID),
            "weekdays": analysis.WEEKDAYS}


def api_fitness(q, body):
    A = fitness.anchors(UID)
    P = A.get("paces") or {}
    names = [("recovery", "Återhämtning", "Zon 1"), ("easy", "Lugn distans", "Zon 1–2"), ("steady", "Maratonansträngning", "Zon 3"),
             ("hm", "Halvmarafart", "Zon 3–4"), ("threshold", "Tröskel", "Zon 4"), ("10k", "10 km-fart", "Zon 4–5"),
             ("vo2", "Intervaller 2–5 min", "Zon 5"), ("strides", "Stegringslopp", "Kort, ingen pulsstyrning")]
    return {"t_pace": fitness.fmt(A["t_pace"]) if A.get("t_pace") else None, "t_source": A.get("t_source"), "confidence": A.get("confidence"),
            "lthr": A.get("lthr"), "lthr_source": A.get("lthr_source"), "zones": A.get("zones"), "notes": A.get("notes"),
            "paces": [{"name": n, "zone": z, "pace": fitness.rng(P[k])} for k, n, z in names if k in P],
            "pred": [{"name": k, "time": fitness.clock(v)} for k, v in (A.get("pred") or {}).items()]}


def api_profile(q, body):
    p = db.get(UID, "profile", {}) or {}
    for k, src in (("lthr", "lthr_source"), ("threshold_pace_s", "t_pace_source")):
        if k in body and body[k] != p.get(k):
            p.pop(src, None)                  # eget värde ersätter testet
    if "max_hr" in body and body["max_hr"] != p.get("max_hr"):
        p["max_hr_user"] = bool(body["max_hr"])
    for k, v in body.items():
        if k in db.DEFAULT_PROFILE:
            p[k] = v
    if body.get("city") and body.get("city") != db.profile(UID).get("city") or (body.get("city") and "lat" not in body):
        try:
            g = weather.geocode(body["city"])
            if g:
                p.update({"city": g["city"], "lat": g["lat"], "lon": g["lon"]})
        except Exception:
            pass
    db.put(UID, "profile", p)
    db.put(UID, "onboarded", True)
    after_change()
    return db.profile(UID)


KNOWN_RACES = (("göteborgsvarvet", 21.0975), ("halvmar", 21.0975), ("half", 21.0975), ("maraton", 42.195), ("marathon", 42.195),
               ("lidingöloppet", 30.0), ("milen", 10.0), ("10 km", 10.0), ("5 km", 5.0))


def known_distance(title):
    t = (title or "").lower()
    return next((km for name, km in KNOWN_RACES if name in t), None)


def api_goal_save(q, body):
    if not body.get("title") or not body.get("date"):
        raise Bad("Målet behöver namn och datum.")
    if not body.get("distance_km"):
        body["distance_km"] = known_distance(body["title"])
    if not body.get("distance_km"):
        raise Bad("Ange loppets distans i km, den styr långpass och loppfart.")
    dt.date.fromisoformat(body["date"])
    args = (body["title"], body.get("kind") or "lopp", body["date"], body.get("distance_km"), body.get("target_time_s"),
            1 if body.get("is_primary") else 0, body.get("note"))
    if body.get("is_primary"):
        db.run("UPDATE goals SET is_primary=0 WHERE user_id=?", (UID,))
    if body.get("id"):
        db.run("UPDATE goals SET title=?,kind=?,date=?,distance_km=?,target_time_s=?,is_primary=?,note=? WHERE id=? AND user_id=?",
               args + (body["id"], UID))
    else:
        db.run("INSERT INTO goals(title,kind,date,distance_km,target_time_s,is_primary,note,user_id) VALUES(?,?,?,?,?,?,?,?)", args + (UID,))
    after_change()
    return {"ok": True}


def api_goal_delete(q, body, gid):
    db.run("DELETE FROM goals WHERE id=? AND user_id=?", (gid, UID))
    after_change()
    return {"ok": True}


def api_connections(q, body):
    return {"connections": connections(), "redirect": redirect_uri()}


def api_conn_save(q, body, cid):
    if cid not in CONNECTORS:
        raise Bad("Okänd källa.")
    cur = db.get(UID, "conn_" + cid) or {}
    for f in CONNECTORS[cid].INFO["fields"]:
        v = (body.get(f["key"]) or "").strip()
        if v:
            cur[f["key"]] = v
    db.put(UID, "conn_" + cid, cur)
    if cid == "garmin":
        db.run("DELETE FROM settings WHERE user_id=? AND key='garmin_token'", (UID,))
        return sync_all()
    return {"ok": True}


def api_conn_delete(q, body, cid):
    for k in ("conn_" + cid, cid + "_token", cid + "_synced", cid + "_result"):
        db.run("DELETE FROM settings WHERE user_id=? AND key=?", (UID, k))
    return {"ok": True}


def api_sync(q, body):
    return sync_all()


def api_notes(q, body):
    return analysis.active_notes(UID)


def api_note_add(q, body):
    if not (body.get("text") or "").strip():
        raise Bad("Skriv vad det gäller.")
    days = max(1, min(60, int(body.get("days") or 7)))
    db.run("INSERT INTO notes(user_id,ts,kind,text,body_part,severity,active_until) VALUES(?,?,?,?,?,?,?)",
           (UID, time.time(), body.get("kind") or "injury", body["text"].strip()[:300], (body.get("body_part") or "").strip()[:60] or None,
            max(0, min(3, int(body.get("severity") or 0))), (dt.date.today() + dt.timedelta(days=days)).isoformat()))
    after_change()
    return {"ok": True}


def api_note_delete(q, body, nid):
    db.run("DELETE FROM notes WHERE id=? AND user_id=?", (nid, UID))
    after_change()
    return {"ok": True}


def api_chat_get(q, body):
    return {"messages": db.q("SELECT role,text,ts FROM chat WHERE user_id=? ORDER BY id DESC LIMIT 40", (UID,))[::-1],
            "agent": agent.status(UID)}


def api_chat_post(q, body):
    t = (body.get("text") or "").strip()
    if not t:
        raise Bad("Tomt meddelande.")
    return agent.chat(UID, t[:2000])


def api_agent_cfg(q, body):
    c = db.get(UID, "agent", {}) or {}
    if body.get("model") in ("haiku", "sonnet", "opus"):
        c["model"] = body["model"]
    if isinstance(body.get("comment_new"), bool):
        c["comment_new"] = body["comment_new"]
    if "sync_hours" in body:
        c["sync_hours"] = max(0.0, min(48.0, float(body["sync_hours"])))
    db.put(UID, "agent", c)
    return agent.status(UID)


ROUTES = [
    ("GET", "/api/state", api_state), ("GET", "/api/week", api_week), ("POST", "/api/week/replan", api_replan),
    ("POST", "/api/session/", api_session), ("GET", "/api/session/", api_session_get), ("GET", "/api/today", api_today),
    ("GET", "/api/analysis", api_analysis), ("GET", "/api/activity/", api_activity), ("GET", "/api/streams/", api_streams), ("POST", "/api/strengthkind/", api_strength_kind),
    ("GET", "/api/soreness", api_soreness_get), ("POST", "/api/soreness", api_soreness), ("POST", "/api/exlog", api_exlog), ("GET", "/api/activities", api_activities), ("GET", "/api/insights", api_insights), ("GET", "/api/fitness", api_fitness),
    ("POST", "/api/profile", api_profile), ("POST", "/api/goals", api_goal_save), ("DELETE", "/api/goals/", api_goal_delete),
    ("GET", "/api/connections", api_connections), ("POST", "/api/connections/", api_conn_save),
    ("DELETE", "/api/connections/", api_conn_delete), ("POST", "/api/sync", api_sync),
    ("GET", "/api/notes", api_notes), ("POST", "/api/notes", api_note_add), ("DELETE", "/api/notes/", api_note_delete),
    ("GET", "/api/chat", api_chat_get), ("POST", "/api/chat", api_chat_post), ("POST", "/api/agent", api_agent_cfg),
]


class Handler(BaseHTTPRequestHandler):
    server_version = "Pacemate/1.0"

    def log_message(self, fmt, *args):
        pass

    def send_json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def html(self, text, code=200):
        data = ("<!doctype html><meta charset=utf-8><body style='font-family:system-ui;padding:40px'>%s"
                "<p><a href='/#installningar'>Tillbaka till appen</a>" % text).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def static(self, path):
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        full = os.path.normpath(os.path.join(WEB, rel))
        if not full.startswith(WEB) or not os.path.isfile(full):
            self.send_error(404)
            return
        with open(full, "rb") as f:
            data = f.read()
        ctype = "application/manifest+json" if full.endswith(".webmanifest") else (mimetypes.guess_type(full)[0] or "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or "javascript" in ctype else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def handle_any(self, method):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        path = u.path
        if not path.startswith("/api/"):
            return self.static(path) if method == "GET" else self.send_error(405)
        # Skydd mot att andra webbsidor anropar den lokala servern
        origin = self.headers.get("Origin")
        oh = urllib.parse.urlparse(origin).hostname if origin else None
        allowed = {h.split(":")[0] for h in (self.headers.get("Host"), self.headers.get("X-Forwarded-Host")) if h}
        if origin and oh not in allowed and not (oh or "").endswith(".ts.net"):       # .ts.net = egna enheter via Tailscale
            return self.send_json({"error": "Otillåten avsändare."}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            if path == "/api/wahoo/start":
                self.send_response(302)
                self.send_header("Location", wahoo.authorize_url(UID, redirect_uri()))
                self.end_headers()
                return
            if path == "/api/wahoo/callback":
                if not q.get("code"):
                    return self.html("<h2>Wahoo gav ingen kod</h2><p>%s</p>" % (q.get("error_description") or q.get("error") or ""), 400)
                wahoo.exchange(UID, q["code"], redirect_uri())
                r = sync_all()
                return self.html("<h2>Wahoo är anslutet</h2><p>%d nya pass hämtades.</p>" % r.get("new", 0))
            if path == "/api/import" and method == "POST":
                if n > 60 * 1024 * 1024:
                    raise Bad("Filen är större än 60 MB.")
                new, seen = fileimport.import_bytes(UID, q.get("filename", "fil"), raw)
                if new:
                    after_change()
                return self.send_json({"new": new, "seen": seen})
            body = json.loads(raw.decode("utf-8")) if raw else {}
            for m, prefix, fn in ROUTES:
                if m != method:
                    continue
                if prefix.endswith("/") and path.startswith(prefix) and len(path) > len(prefix):
                    arg = path[len(prefix):]
                    return self.send_json(fn(q, body, int(arg) if arg.isdigit() else arg))
                if path == prefix:
                    return self.send_json(fn(q, body))
            self.send_json({"error": "Finns inte."}, 404)
        except (Bad, garmin.ApiError, wahoo.ApiError, ValueError) as e:
            self.send_json({"error": str(e)}, 400)
        except Exception as e:
            traceback.print_exc()
            self.send_json({"error": "Internt fel: %s" % e}, 500)

    def do_GET(self):
        self.handle_any("GET")

    def do_POST(self):
        self.handle_any("POST")

    def do_DELETE(self):
        self.handle_any("DELETE")


def background_upgrade():
    try:
        if db.get(UID, "streams_version") != streams.VERSION:
            print("Läser om sparade pass i bakgrunden ...")
            streams.upgrade(UID)
            after_change()
            print("Klart: sparade pass omlästa.")
    except Exception:
        traceback.print_exc()


def main():
    db.init()
    for g in db.q("SELECT id,title FROM goals WHERE distance_km IS NULL"):       # mål sparade utan distans
        if known_distance(g["title"]):
            db.run("UPDATE goals SET distance_km=? WHERE id=?", (known_distance(g["title"]), g["id"]))
    if not db.get(UID, "upper_split_v1"):      # överkropp planeras nu som push och pull: gamla önskemål om "överkropp" behövs inte
        db.put(UID, "plan_requests", [r for r in (db.get(UID, "plan_requests", []) or []) if r.get("kind") != "strength_upper"])
        db.put(UID, "upper_split_v1", True)
        after_change()
    if fitness.cleanup_profile(UID) | fitness.record_tests(UID):
        db.run("DELETE FROM cache WHERE key LIKE 'hrmax:%'")
        after_change()
    analysis.reclassify_all(UID)
    analysis.rematch(UID, (dt.date.today() - dt.timedelta(days=14)).isoformat())
    if db.get(UID, "plan_version") != PLAN_VERSION:       # ny version av passbiblioteket: bygg om planen
        db.run("UPDATE plan_sessions SET pinned=0 WHERE user_id=? AND status='planned'", (UID,))
        after_change()
        db.put(UID, "plan_version", PLAN_VERSION)
    threading.Thread(target=auto_sync_loop, daemon=True).start()
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    # Omläsning av sparade FIT-filer efter en uppdatering görs i bakgrunden: filerna kan ligga i iCloud och ta tid att
    # hämta, och appen ska svara direkt. Planen räknas om när det är klart.
    threading.Thread(target=background_upgrade, daemon=True).start()
    print("Pacemate körs på http://localhost:%d  (avsluta med Ctrl+C)" % PORT)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
