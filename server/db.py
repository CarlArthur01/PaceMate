"""SQLite-lager. Alla tabeller har user_id så att fler användare kan läggas till utan ombyggnad."""
import json
import os
import sqlite3
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("PT_DB", os.path.join(ROOT, "data", "pt.sqlite"))
_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, created REAL);
CREATE TABLE IF NOT EXISTS settings(user_id INTEGER, key TEXT, value TEXT, PRIMARY KEY(user_id,key));
CREATE TABLE IF NOT EXISTS activities(
  id INTEGER PRIMARY KEY, user_id INTEGER, source TEXT, source_id TEXT,
  sport TEXT, name TEXT, start_utc REAL, date TEXT, weekday INTEGER, hour INTEGER,
  duration_s REAL, distance_m REAL, avg_hr REAL, max_hr REAL, elev_m REAL, avg_power REAL,
  intensity TEXT, load REAL, duplicate_of INTEGER, raw TEXT,
  UNIQUE(user_id, source, source_id));
CREATE INDEX IF NOT EXISTS act_date ON activities(user_id, date);
CREATE TABLE IF NOT EXISTS daily_health(
  user_id INTEGER, date TEXT, hrv_ms REAL, sleep_s REAL, resting_hr REAL, stress REAL, raw TEXT,
  PRIMARY KEY(user_id,date));
CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY, user_id INTEGER, title TEXT, kind TEXT, date TEXT,
  distance_km REAL, target_time_s REAL, is_primary INTEGER DEFAULT 0, status TEXT DEFAULT 'active', note TEXT);
CREATE TABLE IF NOT EXISTS plan_sessions(
  id INTEGER PRIMARY KEY, user_id INTEGER, date TEXT, sport TEXT, kind TEXT, title TEXT,
  description TEXT, duration_min REAL, distance_km REAL, intensity TEXT, hard INTEGER DEFAULT 0,
  status TEXT DEFAULT 'planned', reason TEXT, activity_id INTEGER);
CREATE INDEX IF NOT EXISTS plan_date ON plan_sessions(user_id, date);
CREATE TABLE IF NOT EXISTS plan_weeks(
  user_id INTEGER, week_start TEXT, phase TEXT, summary TEXT, generated REAL, PRIMARY KEY(user_id, week_start));
CREATE TABLE IF NOT EXISTS notes(
  id INTEGER PRIMARY KEY, user_id INTEGER, ts REAL, kind TEXT, text TEXT,
  body_part TEXT, severity INTEGER DEFAULT 0, active_until TEXT);
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY, user_id INTEGER, ts REAL, role TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS agent_log(id INTEGER PRIMARY KEY, user_id INTEGER, ts REAL, trigger TEXT,
  model TEXT, cost_usd REAL, ok INTEGER, error TEXT);
CREATE TABLE IF NOT EXISTS activity_streams(
  activity_id INTEGER PRIMARY KEY, user_id INTEGER, status TEXT, n INTEGER, data BLOB, laps TEXT,
  summary TEXT, error TEXT, fetched REAL);
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, ts REAL, value TEXT);
CREATE TABLE IF NOT EXISTS exercise_log(id INTEGER PRIMARY KEY, user_id INTEGER, date TEXT, session_id INTEGER,
  exercise TEXT, weight REAL, reps TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS exlog_ex ON exercise_log(user_id, exercise, date);
"""


def conn():
    c = getattr(_local, "c", None)
    if c is None:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        c = sqlite3.connect(DB_PATH, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        _local.c = c
    return c


MIGRATIONS = [("activities", "hard", "INTEGER DEFAULT 0"), ("activities", "structure", "TEXT"),
              ("activities", "z1_s", "REAL"), ("activities", "z2_s", "REAL"), ("activities", "z3_s", "REAL"),
              ("plan_sessions", "pinned", "INTEGER DEFAULT 0"), ("plan_sessions", "detail", "TEXT")]


def init():
    c = conn()
    c.executescript(SCHEMA)
    for table, col, typ in MIGRATIONS:
        if col not in [r[1] for r in c.execute("PRAGMA table_info(%s)" % table)]:
            c.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, typ))
    if not c.execute("SELECT 1 FROM users").fetchone():
        c.execute("INSERT INTO users(id,name,created) VALUES(1,'Jag',?)", (time.time(),))
        seed = os.path.join(ROOT, "data", "seed.json")       # valfria startvärden, se data/seed.example.json
        if os.path.isfile(seed):
            with open(seed, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("profile"):
                c.execute("INSERT INTO settings(user_id,key,value) VALUES(1,'profile',?)", (json.dumps(d["profile"]),))
            for g in d.get("goals", []):
                c.execute("INSERT INTO goals(user_id,title,kind,date,distance_km,target_time_s,is_primary) VALUES(1,?,?,?,?,?,?)",
                          (g["title"], g.get("kind", "lopp"), g["date"], g.get("distance_km"), g.get("target_time_s"), 1 if g.get("is_primary") else 0))
    c.commit()


def q(sql, args=()):
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def one(sql, args=()):
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def run(sql, args=()):
    c = conn()
    cur = c.execute(sql, args)
    c.commit()
    return cur.lastrowid


def get(uid, key, default=None):
    r = one("SELECT value FROM settings WHERE user_id=? AND key=?", (uid, key))
    if not r:
        return default
    try:
        return json.loads(r["value"])
    except Exception:
        return default


def put(uid, key, value):
    run("INSERT INTO settings(user_id,key,value) VALUES(?,?,?) "
        "ON CONFLICT(user_id,key) DO UPDATE SET value=excluded.value", (uid, key, json.dumps(value)))


DEFAULT_PROFILE = {
    "name": "",
    "city": "Stockholm", "lat": 59.33, "lon": 18.07,
    "hours_per_week": 6.5,
    "available_days": [0, 1, 2, 3, 4, 5, 6],   # 0 = måndag
    "max_hr": None,
    "has_gym": True, "has_treadmill": True, "has_trainer": False, "has_bike": True, "has_power_meter": False,
    "min_ride_temp_c": 0,      # lägsta effektiva temperatur för cykling ute
    "min_run_temp_c": -15,
    "long_run_day": None,      # None = lär av historiken
    "strength_per_week": 2,    # äldre inställning, ersatt av de två nedan
    "legs_per_week": None,     # None = enligt forskningen: 2 i grund- och uppbyggnadsfas, 1 i loppspecifik fas
    "upper_per_week": 1,       # överkropp och bål på lugna dagar, utöver veckans konditionstid
    "weekly_run_km": 25,       # används tills historik finns
    "lthr": None,              # tröskelpuls, från test eller egen inmatning
    "threshold_pace_s": None, "threshold_date": None,       # tröskelfart i s/km
    "bench_km": None, "bench_time_s": None, "bench_date": None,   # senaste lopp
}


def profile(uid):
    p = dict(DEFAULT_PROFILE)
    p.update(get(uid, "profile", {}) or {})
    return p


def cache_get(key, max_age_s):
    r = one("SELECT ts,value FROM cache WHERE key=?", (key,))
    if r and time.time() - r["ts"] < max_age_s:
        return json.loads(r["value"])
    return None


def cache_put(key, value):
    run("INSERT INTO cache(key,ts,value) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET ts=excluded.ts,value=excluded.value",
        (key, time.time(), json.dumps(value)))
