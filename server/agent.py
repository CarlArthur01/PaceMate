"""Coachen. Körs via Claude Code på datorn (`claude -p`) med användarens abonnemang.

Sparsam med förbrukning: anropas bara när användaren skriver, och (om påslaget) en gång per synk
med nya pass. All räkning görs i kod; modellen får en kort sammanfattning. Behöver den detaljer i ett pass
(varv, intervaller, puls och fart över tid) ber den om det med "need" och får då ett extra anrop med
just den datan (se streams.py). Högst två sådana rundor per fråga.
Modellens svar får bara ändra det som är vitlistat nedan. Själva schemat byggs alltid av regelmotorn.
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
import time

from . import analysis, db, fitness, planner, streams

MAX_NEED_ROUNDS = 2

RULES = """Regler du ska hålla dig till (från appens kunskapsbas, bygger på metaanalyser och konsensus):
- Intensitet förankras i tröskelfart och tröskelpuls, aldrig i procent av maxpuls. Använd användarens fem pulszoner och farter från lägesbilden.
- Löppass styrs på fart i första hand, puls är tak på lugna pass, ansträngning 1-10 är kontroll.
- Mest lugn träning (zon 1-2). Motionärer: pyramidal fördelning. Högst två hårda konditionspass per vecka.
- Inget löppass mer än 10 % längre än längsta löppasset senaste 30 dagarna.
- Tung benstyrka och hårda löppass på olika dagar eller med minst 6 h emellan, löpning först. Aldrig tung benstyrka dagen före nyckelpass.
- Tung styrka (få repetitioner) och hopp förbättrar löpekonomi. Minst 10 veckors block.
- HRV och sömn får flytta eller stryka hårda pass men styr inte hela schemat. Trender, inte enstaka värden.
- Formtoppning: högst 3 veckor, volym ned 40–60 %, intensitet och antal pass kvar.
- Cykling kan ersätta lugn löpning, inte nyckelpass. Vid känningar: byt löpning mot cykel eller annan kondition.
- Smärta som håller i sig eller förvärras: rekommendera fysioterapeut eller läkare. Ställ inga diagnoser."""

SYSTEM = """Du är coach i en träningsapp för löpning, cykling och styrka. Svara på svenska, kort och konkret, som en kunnig tränare.
Du får en sammanfattning av användarens läge. Schemat byggs av en regelmotor: du ändrar det genom att registrera känningar,
ändra inställningar eller be om omplanering, inte genom att hitta på egna pass.

%s

Svara med ENBART ett JSON-objekt, inget annat:
{"reply": "ditt svar till användaren",
 "notes": [{"kind": "injury|soreness|feeling|info", "text": "kort", "body_part": "t.ex. vänster vad, för soreness en av legs/push/pull/core", "severity": 0-3, "days": antal dagar noteringen ska gälla}],
 "profile": {valfria nycklar av: hours_per_week, legs_per_week (benpass/vecka), upper_per_week (överkroppspass/vecka på lugna dagar, utöver konditionstiden), available_days (lista 0-6, 0=måndag), long_run_day (0-6), min_ride_temp_c, has_trainer, has_gym, has_bike},
 "skip": [id på pass som ska strykas],
 "move": [{"id": pass-id, "date": "ÅÅÅÅ-MM-DD"}],
 "add": [{"kind": "strength_legs|strength_push|strength_pull|strength_upper|easy|cross|rest", "date": "ÅÅÅÅ-MM-DD"}],
 "strength_kind": [{"pass": id på genomfört styrkepass, "groups": ["legs", "push", "pull", "core"] (de som tränades)}],
 "replan": true om veckan bör planeras om}
Utelämna nycklar du inte behöver.
add lägger in ett pass en viss dag (högst 14 dagar fram), eller vila med kind "rest". Använd det när användaren ber om ett pass
eller en vilodag, eller när veckan saknar något som regelmotorn missat, t.ex. benstyrka. Följ ändå reglerna: ingen tung benstyrka
dagen före ett hårt löppass. Ett struket pass gör dagen till vilodag. strength_kind rättar vad ett genomfört styrkepass var, när
användaren säger det eller när klockans övningsdata (ben/överkropp nedan) är fel eller saknas.

Styrka delas i muskelgrupper: legs (ben), push (bröst, axlar, triceps), pull (rygg, biceps) och core (bål). Regelmotorn
lägger aldrig samma grupp två dagar i rad och benen helst med 72 timmar emellan. Säger användaren att ett pass var t.ex.
push och bål, rätta med strength_kind. Säger användaren att hen har träningsvärk, registrera en note med kind "soreness",
body_part legs/push/pull/core och days 2 (en note per grupp). Då flyttas styrka för gruppen, och vid ömma ben även
hårda pass och långpass, automatiskt tills värken släppt. Du behöver inte stryka eller flytta passen själv.

Id: [id 12] är ett planerat pass i schemat, [pass 123] är ett genomfört pass. Ett planerat pass och passet som genomförde det är samma träning, inte två poster.
Tröskelpuls, maxpuls, vilopuls, zoner och farter räknas fram av appen ur dina data enligt kunskapsbasen. Använd dem som de står.
Du kan inte ändra dem. Ser du något som verkar fel, säg det och förklara vad i datan som pekar åt annat håll.

Passdetaljer: genomförda pass har id ([pass 123]). Appen har sekunddata (puls, fart, kadens, ev. watt, höjd), klockans varv
och färdig analys per intervall för de flesta pass. Behöver du detaljer för att svara bra, t.ex. hur pulsen steg och föll i
intervallerna eller hur farten höll, svara ENBART med {"need": [{"pass": id}]} utan reply. Du får då varv, analys per arbetsdel
och en översikt per minut. Vill du zooma in, ange även "from_s" och "to_s" (sekunder från passets start) och gärna "step_s"
(t.ex. 5) så får du tät data för just den delen. Högst 3 pass per begäran och bara det du verkligen behöver. Påstå aldrig att du har flyttat, strukit eller ändrat något utan att ta med motsvarande åtgärd i JSON.
Flytta aldrig ett hårt pass till en dag bredvid ett annat hårt pass. Pass märkta "hårt" eller "intervaller" under genomfört är hårda oavsett snittpuls. severity: 1 lätt känning, 2 påverkar träningen, 3 smärta som hindrar löpning.
Använd notes så fort användaren nämner känningar, sjukdom, trötthet, resor eller annat som påverkar träningen."""


def find_claude():
    p = os.environ.get("PT_CLAUDE") or shutil.which("claude")
    if p:
        return p
    home = os.path.expanduser("~")
    for c in (home + "/.claude/local/claude", home + "/.local/bin/claude", "/opt/homebrew/bin/claude", "/usr/local/bin/claude",
              home + "/.npm-global/bin/claude"):
        if os.path.isfile(c):
            return c
    return None


def status(uid):
    month = dt.date.today().replace(day=1)
    since = time.mktime(month.timetuple())
    r = db.one("SELECT COUNT(*) n, COALESCE(SUM(cost_usd),0) c FROM agent_log WHERE user_id=? AND ts>=? AND ok=1", (uid, since))
    last_err = db.one("SELECT error, ts FROM agent_log WHERE user_id=? AND ok=0 ORDER BY ts DESC LIMIT 1", (uid,))
    cfg = config(uid)
    return {"found": bool(find_claude()), "path": find_claude(), "calls_month": r["n"], "cost_month_usd": round(r["c"], 2),
            "last_error": last_err["error"] if last_err and time.time() - last_err["ts"] < 86400 else None, "config": cfg}


def config(uid):
    c = {"model": "sonnet", "comment_new": True}
    c.update(db.get(uid, "agent", {}) or {})
    return c


def call(uid, prompt, trigger, system=None):
    """Kör ett anrop. Returnerar (text, fel)."""
    exe = find_claude()
    cfg = config(uid)
    if not exe:
        return None, ("Claude Code hittades inte på den här datorn. Installera det och logga in med ditt Claude-konto, "
                      "eller ange sökvägen i miljövariabeln PT_CLAUDE.")
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)        # annars debiteras API-nyckeln i stället för abonnemanget
    base = [exe, "-p", "--output-format", "json", "--model", cfg["model"]]
    full = prompt
    try:
        r = None
        if system:
            r = subprocess.run(base + ["--max-turns", "2", "--system-prompt", system], input=prompt, capture_output=True,
                               text=True, timeout=180, env=env, cwd=tempfile.gettempdir())
            if r.returncode != 0 and "unknown option" in (r.stderr or "").lower():
                r, full = None, system + "\n\n" + prompt      # äldre version av Claude Code: skicka allt som en prompt
        if r is None:
            r = subprocess.run(base, input=full, capture_output=True, text=True, timeout=180, env=env, cwd=tempfile.gettempdir())
    except subprocess.TimeoutExpired:
        err = "Coachen svarade inte inom tre minuter."
        db.run("INSERT INTO agent_log(user_id,ts,trigger,model,cost_usd,ok,error) VALUES(?,?,?,?,0,0,?)", (uid, time.time(), trigger, cfg["model"], err))
        return None, err
    except OSError as e:
        return None, "Kunde inte starta Claude Code: %s" % e
    text, cost, err = None, 0.0, None
    try:
        d = json.loads(r.stdout)
        if isinstance(d, list):                      # vissa versioner ger en lista av händelser
            d = next((x for x in reversed(d) if isinstance(x, dict) and x.get("type") == "result"), {})
        text = d.get("result")
        cost = float(d.get("total_cost_usd") or d.get("cost_usd") or 0)
        if d.get("is_error"):
            err, text = str(text or "okänt fel"), None
    except Exception:
        err = (r.stderr or r.stdout or "inget svar").strip()[:300]
    if not text and not err:
        err = (r.stderr or "tomt svar").strip()[:300]
    if err:
        low = err.lower()
        if "login" in low or "auth" in low or "credential" in low:
            err = "Claude Code är inte inloggat, eller inloggningen har gått ut. Öppna Terminal, kör claude auth login och logga in med ditt Claude-konto. Pacemate behöver inte startas om. (%s)" % err[:120]
        elif "credit" in low or "limit" in low or "quota" in low:
            err = "Månadens kredit för automatiska anrop verkar vara slut eller inte aktiverad i ditt Claude-konto. (%s)" % err[:120]
    db.run("INSERT INTO agent_log(user_id,ts,trigger,model,cost_usd,ok,error) VALUES(?,?,?,?,?,?,?)",
           (uid, time.time(), trigger, cfg["model"], cost, 0 if err else 1, err))
    return text, err


def context(uid):
    """Kort lägesbild till modellen."""
    today = dt.date.today()
    p = db.profile(uid)
    pat = analysis.patterns(uid)
    wk = planner.get_week(uid, planner.monday_of(today))
    goal = planner.primary_goal(uid, today)
    h = analysis.health_trend(uid)
    L = ["Idag: %s %s." % (analysis.WEEKDAYS[today.weekday()], today.isoformat())]
    L.append("Profil: %s, mål %.1f h/vecka, gym: %s, inomhustrainer: %s, cykel: %s, maxpuls: %s." % (
        p.get("city"), p["hours_per_week"], "ja" if p["has_gym"] else "nej", "ja" if p["has_trainer"] else "nej",
        "ja" if p["has_bike"] else "nej", round(analysis.max_hr(uid) or 0) or "okänd"))
    if goal:
        days = (dt.date.fromisoformat(goal["date"]) - today).days
        L.append("Huvudmål: %s, %g km, %s (om %d dagar)%s." % (goal["title"], goal["distance_km"] or 0, goal["date"], days,
                 ", måltid " + planner.fmt_time(goal["target_time_s"]) if goal.get("target_time_s") else ""))
    if pat.get("enough"):
        bs = pat.get("by_sport", {})
        L.append("Mönster senaste %s veckorna: %.1f h/vecka, %s. Tränar oftast %s, vanligen %s. Längsta löppass %s km. Lugn fart %s. Zonfördelning %s." % (
            pat["weeks"], pat["hours_per_week"],
            ", ".join("%s %.1f pass/v%s" % (analysis.SPORT_NAMES[k], v["per_week"], (" %.0f km/v" % v["km_per_week"]) if k == "run" else "") for k, v in bs.items()),
            ", ".join(analysis.WEEKDAYS[d] for d in pat.get("usual_days", [])) or "oregelbundet", pat.get("usual_time"),
            pat.get("longest_run_km"), analysis.fmt_pace(pat.get("easy_pace_s")), pat.get("zone_share")))
    else:
        L.append("Mönster: för lite synkad historik ännu (%d pass)." % pat.get("n", 0))
    A = fitness.anchors(uid)
    if A.get("t_pace"):
        P = A["paces"]
        L.append("Form: tröskelfart %s/km (%s, säkerhet %s), tröskelpuls %s (%s). Farter: lugnt %s, tröskel %s, intervaller %s, halvmarafart %s. Prognos halvmaraton %s." % (
            fitness.fmt(A["t_pace"]), A["t_source"], A["confidence"], A.get("lthr"), A.get("lthr_source"),
            fitness.rng(P["easy"]), fitness.rng(P["threshold"]), fitness.rng(P["vo2"]), fitness.rng(P["hm"]), fitness.clock(A["pred"]["Halvmaraton"])))
        if A.get("zones"):
            L.append("Pulszoner (procent av tröskelpuls enligt Friel): " + ", ".join("zon %d %s %s" % (z["z"], z["name"].lower(), fitness.hr(A, z["z"])) for z in A["zones"]) + ".")
    if A.get("lthr") or A.get("hrmax"):
        L.append("Fysiologi (uträknat av appen ur sekunddatan, använd dessa och räkna inte om dem): tröskelpuls %s (%s, säkerhet %s); maxpuls %s (%s); vilopuls %s (%s)%s." % (
            A.get("lthr") or "okänd", A.get("lthr_source") or "-", A.get("lthr_confidence") or "-", A.get("hrmax") or "okänd", A.get("hrmax_source") or "-",
            A.get("hr_rest") or "okänd", A.get("hr_rest_source") or "-",
            (", tröskelpulsen motsvarar %d %% av pulsreserven" % A["lthr_pct_hrr"]) if A.get("lthr_pct_hrr") else ""))
    if A.get("hr_at_pace30"):
        L.append("Kontroll ur %d jämna 5-minutersblock senaste 6 veckorna: puls cirka %d i 30-minutersfart %s/km och %d i tröskelfart (60 min) %s/km, spridning ±%d." % (
            A["hr_pace_fit"]["n"], A["hr_at_pace30"], fitness.fmt(A["pace30"]), A["hr_at_tpace"], fitness.fmt(A["t_pace"]), round(A["hr_pace_fit"]["sd"])))
    if A.get("notes"):
        L.append("Appens kommentarer om värdena: " + " ".join(A["notes"]))
    T = A.get("test")
    if T and T.get("start_s") is not None:
        L.append("Senaste tröskeltest %s [pass %d]: snabbaste 30 min i passet var min %d–%d, %.2f km i %s/km, puls första 10 min %s, sista 20 min %s (= tröskelpuls), sista 5 min %s. "
                 "Tröskelfarten är farten för 60 min (Daniels T-fart), räknad från testet med Riegel, och är därför långsammare än testfarten." % (
                     T["date"], T["activity_id"], T["start_s"] // 60, T["end_s"] // 60, T["dist_m"] / 1000.0, fitness.fmt(T["pace_s"]),
                     round(T["hr_first10"]), round(T["hr_last20"]), round(T["hr_last5"])))
    if h.get("hrv_baseline"):
        L.append("HRV: %s ms senaste 7 dagarna mot baslinje %s%s." % (h["hrv_recent"], h["hrv_baseline"], " (lågt)" if h.get("hrv_low") else ""))
    if h.get("sleep_h_3d"):
        L.append("Sömn: %.1f h i snitt senaste 3 nätterna." % h["sleep_h_3d"])
    s = wk.get("summary") or {}
    L.append("Veckan: fas %s%s. Mål %s h, %s km löpning." % (s.get("phase_name"), " (avlastning)" if s.get("deload") else "",
                                                             s.get("hours_target"), s.get("run_km_target")))
    for d in wk["days"]:
        w = d["weather"]
        row = "%s %s (%s till %s °C%s): " % (d["weekday"], d["date"][5:], round(w["tmin"]) if w["tmin"] is not None else "?",
                                              round(w["tmax"]) if w["tmax"] is not None else "?", ", halkrisk" if w["icy"] else "")
        items = ["[id %d] %s %d min%s (%s)" % (x["id"], x["title"], x["duration_min"] or 0, (", %.1f km" % x["distance_km"]) if x["distance_km"] else "",
                                                {"planned": "planerat", "done": "gjort", "missed": "missat", "skipped": "struket", "moved": "flyttat"}.get(x["status"], x["status"]))
                 for x in d["sessions"]]
        items += ["genomfört [pass %d]: %s%s %d min%s%s%s%s%s" % (
            a["id"], a["name"], _skind(uid, a), a["duration_s"] / 60, (", %.1f km" % (a["distance_m"] / 1000)) if a["distance_m"] else "",
            (", snittpuls %d" % a["avg_hr"]) if a["avg_hr"] else "",
            (", %s%s" % (a["structure"], " (hårt)" if a["hard"] else "")) if a.get("structure") else "",
            (", %d min i tempo eller hårdare" % round(((a.get("z2_s") or 0) + (a.get("z3_s") or 0)) / 60)) if a.get("z1_s") is not None else "",
            _brief(uid, a["id"]))
            for a in d["activities"]]
        L.append(row + ("; ".join(items) or "vila"))
    if s.get("reasons"):
        L.append("Varför veckan ser ut så: " + " ".join(s["reasons"]))
    mon = wk["days"][0]["date"] if wk.get("days") else today.isoformat()
    prev = db.q("SELECT id,date,name,duration_s,distance_m,avg_hr,structure FROM activities WHERE user_id=? AND duplicate_of IS NULL "
                "AND date<? AND date>=? ORDER BY start_utc DESC LIMIT 8", (uid, mon, (today - dt.timedelta(days=21)).isoformat()))
    if prev:
        L.append("Tidigare pass: " + "; ".join("[pass %d] %s %s %d min%s%s%s" % (
            a["id"], a["date"][5:], a["name"], a["duration_s"] / 60, (", %.1f km" % (a["distance_m"] / 1000)) if a["distance_m"] else "",
            (", snittpuls %d" % a["avg_hr"]) if a["avg_hr"] else "", (", " + a["structure"]) if a["structure"] else "") for a in prev))
    sore = analysis.soreness(uid)
    if sore:
        L.append("Träningsvärk just nu: " + ", ".join("%s till och med %s" % (analysis.GROUP_LABELS[g].lower(), u) for g, u in sore.items()) + ".")
    rs = analysis.recent_strength(uid, (today - dt.timedelta(days=4)).isoformat(), today.isoformat())
    if rs:
        L.append("Styrka senaste 4 dagarna: " + "; ".join("%s %s" % (d[5:], " + ".join(analysis.GROUP_LABELS[g].lower() for g in sorted(g_)) or "okänt")
                                                        for d, g_ in sorted(rs.items())) + ".")
    notes = analysis.active_notes(uid)
    if notes:
        L.append("Aktiva noteringar: " + "; ".join("%s%s (nivå %s, till %s)" % (n["text"], (" [%s]" % n["body_part"]) if n["body_part"] else "",
                                                                                n["severity"], n["active_until"] or "tills vidare") for n in notes[:8]))
    return "\n".join(L)


def _skind(uid, a):
    if a.get("sport") != "strength":
        return ""
    i = analysis.strength_info(uid, a["id"])
    if i["groups"]:
        return " (%s, enligt %s)" % (" + ".join(analysis.GROUP_LABELS[g].lower() for g in i["groups"]),
                                     {"du": "dig", "klockan": "klockan", "planen": "planen"}[i["source"]])
    return " (muskelgrupper okända)"


def _brief(uid, aid):
    try:
        b = streams.brief(uid, aid)
    except Exception:
        b = None
    return (". Detaljer: " + b) if b else ""


def ask(uid, prompt, trigger):
    """Ett anrop till coachen. Ber den om passdata får den det i nästa anrop, högst MAX_NEED_ROUNDS gånger.
    Returnerar (tolkat svar, fel)."""
    data = []
    for rnd in range(MAX_NEED_ROUNDS + 1):
        p = prompt
        if data:
            p += "\n\nPASSDATA DU BAD OM\n" + "\n\n".join(data)
            p += ("\n\nSvara nu användaren med reply." if rnd == MAX_NEED_ROUNDS else
                  "\n\nSvara nu användaren med reply. Behöver du mer kan du be om det en gång till med need.")
        out, err = call(uid, p, trigger if rnd == 0 else trigger + " (passdata)", SYSTEM % RULES)
        if err:
            return None, err
        d = _json(out) or {"reply": out.strip()}
        if d.get("need") and not d.get("reply") and rnd < MAX_NEED_ROUNDS:
            data.append(streams.need_text(uid, d["need"]))
            continue
        if not d.get("reply") and d.get("need"):
            d["reply"] = "Jag hann inte gå igenom passdatan. Fråga gärna igen lite mer avgränsat."
        return d, None
    return None, "Coachen gav inget svar."


def _json(text):
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < 0:
        return None
    try:
        return json.loads(text[a:b + 1])
    except Exception:
        return None


PROFILE_KEYS = {"hours_per_week": (float, 1, 30), "legs_per_week": (int, 0, 3), "upper_per_week": (int, 0, 3), "long_run_day": (int, 0, 6),
                "min_ride_temp_c": (float, -20, 25)}
PROFILE_BOOLS = ("has_trainer", "has_gym", "has_bike")


def apply(uid, d):
    """Tillämpar modellens förslag. Bara vitlistade fält, med rimlighetskontroll."""
    changed = []
    today = dt.date.today()
    for n in (d.get("notes") or [])[:5]:
        if not isinstance(n, dict) or not n.get("text"):
            continue
        try:
            days = max(1, min(60, int(n.get("days") or 7)))
            sev = max(0, min(3, int(n.get("severity") or 0)))
        except (TypeError, ValueError):
            days, sev = 7, 0
        kind = n.get("kind") if n.get("kind") in ("injury", "soreness", "feeling", "info") else "info"
        db.run("INSERT INTO notes(user_id,ts,kind,text,body_part,severity,active_until) VALUES(?,?,?,?,?,?,?)",
               (uid, time.time(), kind, str(n["text"])[:300], (str(n["body_part"])[:60] if n.get("body_part") else None), sev,
                (today + dt.timedelta(days=days)).isoformat()))
        changed.append("notering sparad")
    pr = d.get("profile") or {}
    if isinstance(pr, dict) and pr:
        p = db.get(uid, "profile", {}) or {}
        for k, (typ, lo, hi) in PROFILE_KEYS.items():
            if k in pr:
                try:
                    v = typ(pr[k])
                    if lo <= v <= hi:
                        p[k] = v
                        changed.append("inställning ändrad")
                except (TypeError, ValueError):
                    pass
        for k in PROFILE_BOOLS:
            if isinstance(pr.get(k), bool):
                p[k] = pr[k]
                changed.append("inställning ändrad")
        ad = pr.get("available_days")
        if isinstance(ad, list) and ad and all(isinstance(x, int) and 0 <= x <= 6 for x in ad):
            p["available_days"] = sorted(set(ad))
            changed.append("träningsdagar ändrade")
        db.put(uid, "profile", p)
    lim = (today + dt.timedelta(days=14)).isoformat()
    for sid in (d.get("skip") or [])[:7]:
        if isinstance(sid, int):
            db.run("UPDATE plan_sessions SET status='skipped', reason='Struket av coachen.' WHERE id=? AND user_id=? AND status='planned'", (sid, uid))
            changed.append("pass struket")
    for m in (d.get("move") or [])[:7]:
        try:
            date = dt.date.fromisoformat(m["date"]).isoformat()
            if today.isoformat() <= date <= lim:
                db.run("UPDATE plan_sessions SET date=?, pinned=1, reason='Flyttat av coachen.' WHERE id=? AND user_id=? AND status='planned'",
                       (date, int(m["id"]), uid))
                changed.append("pass flyttat")
        except Exception:
            pass
    reqs = db.get(uid, "plan_requests", []) or []
    for a in (d.get("add") or [])[:5]:
        try:
            date = dt.date.fromisoformat(a["date"]).isoformat()
        except (KeyError, TypeError, ValueError):
            continue
        if a.get("kind") in ("strength_legs", "strength_push", "strength_pull", "strength_upper", "easy", "cross", "rest") and today.isoformat() <= date <= lim:
            reqs = [r for r in reqs if not (r["date"] == date and (r["kind"] == a["kind"] or "rest" in (r["kind"], a["kind"])))]
            reqs.append({"date": date, "kind": a["kind"]})
            if a["kind"] == "rest":
                db.run("UPDATE plan_sessions SET status='skipped', reason='Vilodag på din begäran.' WHERE user_id=? AND date=? AND status='planned'", (uid, date))
            changed.append("vilodag inlagd" if a["kind"] == "rest" else "pass inlagt")
    db.put(uid, "plan_requests", reqs)
    sk = db.get(uid, "strength_kinds", {}) or {}
    for x in (d.get("strength_kind") or [])[:5]:
        try:
            aid = int(x["pass"])
        except (KeyError, TypeError, ValueError):
            continue
        groups = x.get("groups") if isinstance(x.get("groups"), list) else analysis._norm_groups(x.get("kind"))
        groups = [g for g in analysis.GROUPS if g in (groups or [])]
        if groups and db.one("SELECT 1 FROM activities WHERE id=? AND user_id=? AND sport='strength'", (aid, uid)):
            sk[str(aid)] = groups
            changed.append("styrkepass rättat")
    db.put(uid, "strength_kinds", sk)
    need = bool(d.get("replan")) or bool(changed)     # flyttade och strukna pass ligger kvar vid omplanering
    return sorted(set(changed)), need


def chat(uid, text):
    db.run("INSERT INTO chat(user_id,ts,role,text) VALUES(?,?,?,?)", (uid, time.time(), "user", text))
    hist = db.q("SELECT role,text FROM chat WHERE user_id=? ORDER BY id DESC LIMIT 7", (uid,))[::-1][:-1]
    prompt = "LÄGE\n" + context(uid)
    if hist:
        prompt += "\n\nSENASTE SAMTALET\n" + "\n".join("%s: %s" % ("Användare" if h["role"] == "user" else "Coach", h["text"][:400]) for h in hist)
    prompt += "\n\nANVÄNDAREN SKRIVER\n" + text
    d, err = ask(uid, prompt, "chatt")
    if err:
        return {"error": err}
    changed, need = apply(uid, d)
    if need:
        planner.replan_current(uid)
        clear_future(uid)
        changed.append("veckan omplanerad")
    reply = str(d.get("reply") or "").strip() or "Noterat."
    db.run("INSERT INTO chat(user_id,ts,role,text) VALUES(?,?,?,?)", (uid, time.time(), "coach", reply))
    return {"reply": reply, "changed": changed}


def clear_future(uid):
    """Kommande veckor byggs om nästa gång de visas."""
    nxt = (planner.monday_of(dt.date.today()) + dt.timedelta(days=7)).isoformat()
    db.run("DELETE FROM plan_sessions WHERE user_id=? AND date>=? AND status='planned'", (uid, nxt))
    db.run("DELETE FROM plan_weeks WHERE user_id=? AND week_start>=?", (uid, nxt))


def comment_new(uid, n_new):
    """En kort kommentar efter synk med nya pass. Ett anrop per synk, inte per pass."""
    if not config(uid).get("comment_new") or not find_claude():
        return None
    prompt = ("LÄGE\n" + context(uid) + "\n\n%d nya pass har just synkats (se 'genomfört' ovan). Ge en kort kommentar på högst tre meningar: "
              "hur passen stämde mot planen och om något bör justeras. Registrera inga noteringar om inget tydligt framgår." % n_new)
    hard = db.q("SELECT id FROM activities WHERE user_id=? AND duplicate_of IS NULL AND hard=1 ORDER BY start_utc DESC LIMIT ?",
                (uid, min(n_new, 2)))
    det = [streams.detail_text(uid, a["id"]) for a in hard if streams.summary(uid, a["id"])]
    if det:                                   # hårda pass: varv och intervaller direkt, utan extra anrop
        prompt += "\n\nPASSDATA FÖR DE NYA HÅRDA PASSEN\n" + "\n\n".join(det)
    d, err = ask(uid, prompt, "nytt pass")
    if err or not d:
        return None
    changed, need = apply(uid, d)
    if need:
        planner.replan_current(uid)
        clear_future(uid)
    reply = str(d.get("reply") or "").strip()
    if reply:
        db.run("INSERT INTO chat(user_id,ts,role,text) VALUES(?,?,?,?)", (uid, time.time(), "coach", reply))
    return reply
