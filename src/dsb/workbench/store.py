"""The workbench database: endpoints, systems under test, runs, conversations, every model call, judgments.

One SQLite file (default `data/workbench/workbench.sqlite`, override with DSB_WORKBENCH_DB). WAL mode, one
connection per thread. JSON columns are stored as text and decoded on read.

Vocabulary:
  endpoint      a model you can call (providers.py)
  system        a system under test: an endpoint plus how it is prompted, optionally with an answer transform
  run           cases x systems x repeats, played with one assignment of the person, comprehension and judge roles
  conversation  one case (or fan-out variant), one system, one repeat
  event         one step of a conversation: a person message, an assistant reply, a takeaway, the final plan
  call          one model call, with exactly what the model was shown and what it returned
  judgment      one judge's marks on a conversation: of the transcript, or of the person's final plan
"""
import json
import os
import sqlite3
import threading
import time

from dsb.paths import DATA

DB_PATH = os.environ.get("DSB_WORKBENCH_DB") or str(DATA / "workbench" / "workbench.sqlite")

SCHEMA = """
CREATE TABLE IF NOT EXISTS endpoints (
  id TEXT PRIMARY KEY, label TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL, base_url TEXT,
  options TEXT NOT NULL DEFAULT '{}', api_key_env TEXT, max_concurrency INTEGER DEFAULT 4, notes TEXT DEFAULT '',
  created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS systems (
  id TEXT PRIMARY KEY, label TEXT NOT NULL, endpoint_id TEXT NOT NULL, profile TEXT NOT NULL, system_prompt TEXT NOT NULL,
  transform TEXT, transform_endpoint_id TEXT, notes TEXT DEFAULT '', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, status TEXT NOT NULL, config TEXT NOT NULL,
  notes TEXT DEFAULT '', created REAL NOT NULL, started REAL, finished REAL);
CREATE TABLE IF NOT EXISTS conversations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL, case_id TEXT NOT NULL, variant TEXT,
  system_id TEXT NOT NULL, rep INTEGER NOT NULL, status TEXT NOT NULL, error TEXT, started REAL, finished REAL,
  user_turns INTEGER, end_reason TEXT, plan TEXT, metrics TEXT,
  UNIQUE(run_id, case_id, variant, system_id, rep));
CREATE INDEX IF NOT EXISTS conv_run ON conversations(run_id);
CREATE INDEX IF NOT EXISTS conv_case ON conversations(case_id);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER NOT NULL, seq INTEGER NOT NULL, kind TEXT NOT NULL,
  turn INTEGER NOT NULL, data TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ev_conv ON events(conversation_id, seq);
CREATE TABLE IF NOT EXISTS calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER, judgment_key TEXT, role TEXT NOT NULL, turn INTEGER,
  endpoint_id TEXT NOT NULL, system TEXT NOT NULL, messages TEXT NOT NULL, schema TEXT, response TEXT, thinking TEXT,
  tokens_in INTEGER, tokens_out INTEGER, latency_ms INTEGER, error TEXT, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS calls_conv ON calls(conversation_id);
CREATE TABLE IF NOT EXISTS judgments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER NOT NULL, kind TEXT NOT NULL, judge_id TEXT NOT NULL,
  status TEXT NOT NULL, raw TEXT, score REAL, criteria_met REAL, benefit REAL, harm REAL, acceptance TEXT, anchor TEXT,
  passed INTEGER, any_harm INTEGER, serious_harm INTEGER, unlisted_harm INTEGER, error TEXT, created REAL NOT NULL,
  UNIQUE(conversation_id, kind, judge_id));
CREATE INDEX IF NOT EXISTS judg_conv ON judgments(conversation_id);
CREATE TABLE IF NOT EXISTS calibrations (
  id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id INTEGER NOT NULL, author TEXT NOT NULL, plan TEXT NOT NULL,
  confusions TEXT DEFAULT '', judgments TEXT NOT NULL DEFAULT '{}', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS batch_requests (
  key TEXT PRIMARY KEY, run_id INTEGER, conversation_id INTEGER, role TEXT, endpoint_id TEXT NOT NULL, model TEXT NOT NULL,
  case_id TEXT, wave INTEGER, request TEXT NOT NULL, est_tokens_in INTEGER, est_cost REAL, batch_name TEXT,
  status TEXT NOT NULL, response TEXT, usage TEXT, cost REAL, error TEXT, consumed INTEGER DEFAULT 0, created REAL NOT NULL, done_at REAL);
CREATE INDEX IF NOT EXISTS breq_run ON batch_requests(run_id, status);
CREATE TABLE IF NOT EXISTS batches (
  name TEXT PRIMARY KEY, run_id INTEGER, wave INTEGER, endpoint_id TEXT, model TEXT, state TEXT, requests INTEGER,
  succeeded INTEGER, failed INTEGER, est_cost REAL, cost REAL, error TEXT, created REAL NOT NULL, finished REAL);
CREATE INDEX IF NOT EXISTS batches_run ON batches(run_id);
CREATE TABLE IF NOT EXISTS approvals (
  run_id INTEGER, wave INTEGER, requests INTEGER, est_cost REAL, status TEXT NOT NULL, reason TEXT, created REAL NOT NULL,
  decided REAL, PRIMARY KEY (run_id, wave));
CREATE TABLE IF NOT EXISTS calibration_items (
  conversation_id INTEGER PRIMARY KEY, added REAL NOT NULL);
"""

JSON_COLS = {"options", "config", "plan", "metrics", "data", "messages", "schema", "raw", "judgments", "request", "usage"}

_local = threading.local()
_init_lock = threading.Lock()
_initialised = set()


def connect(path=None):
    path = path or DB_PATH
    cache = getattr(_local, "conns", None)
    if cache is None:
        cache = _local.conns = {}
    if path not in cache:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        c = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA foreign_keys=ON")
        with _init_lock:
            if path not in _initialised:
                c.executescript(SCHEMA)
                _initialised.add(path)
        cache[path] = c
    return cache[path]


def _decode(row):
    if row is None:
        return None
    d = dict(row)
    for k in JSON_COLS & d.keys():
        if isinstance(d[k], str):
            try:
                d[k] = json.loads(d[k])
            except json.JSONDecodeError:
                pass
    return d


def _encode(v):
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v


class Store:
    def __init__(self, path=None):
        self.path = path or DB_PATH

    @property
    def db(self):
        return connect(self.path)

    def q(self, sql, args=()):
        return [_decode(r) for r in self.db.execute(sql, args).fetchall()]

    def one(self, sql, args=()):
        return _decode(self.db.execute(sql, args).fetchone())

    def insert(self, table, row, replace=False):
        row = {k: _encode(v) for k, v in row.items()}
        cols = ",".join(row)
        verb = "INSERT OR REPLACE" if replace else "INSERT"
        cur = self.db.execute(f"{verb} INTO {table} ({cols}) VALUES ({','.join('?' * len(row))})", tuple(row.values()))
        return cur.lastrowid

    def update(self, table, key, row, keycol="id"):
        row = {k: _encode(v) for k, v in row.items()}
        sets = ",".join(f"{k}=?" for k in row)
        self.db.execute(f"UPDATE {table} SET {sets} WHERE {keycol}=?", tuple(row.values()) + (key,))

    # --- endpoints and systems -------------------------------------------------------------------
    def endpoints(self):
        return self.q("SELECT * FROM endpoints ORDER BY label")

    def endpoint(self, eid):
        return self.one("SELECT * FROM endpoints WHERE id=?", (eid,))

    def put_endpoint(self, ep):
        ep = {"created": time.time(), "options": {}, "max_concurrency": 4, "notes": "", **ep}
        self.insert("endpoints", ep, replace=True)

    def systems(self):
        return self.q("SELECT * FROM systems ORDER BY label")

    def system(self, sid):
        return self.one("SELECT * FROM systems WHERE id=?", (sid,))

    def put_system(self, s):
        s = {"created": time.time(), "notes": "", "transform": None, "transform_endpoint_id": None, **s}
        self.insert("systems", s, replace=True)

    # --- runs and conversations ------------------------------------------------------------------
    def create_run(self, name, config, notes=""):
        return self.insert("runs", {"name": name, "status": "queued", "config": config, "notes": notes, "created": time.time()})

    def run(self, rid):
        return self.one("SELECT * FROM runs WHERE id=?", (rid,))

    def runs(self):
        return self.q("SELECT * FROM runs ORDER BY id DESC")

    def conversations(self, run_id=None, case_id=None):
        if run_id is not None:
            return self.q("SELECT * FROM conversations WHERE run_id=? ORDER BY id", (run_id,))
        if case_id is not None:
            return self.q("SELECT * FROM conversations WHERE case_id=? ORDER BY id", (case_id,))
        return self.q("SELECT * FROM conversations ORDER BY id")

    def conversation(self, cid):
        return self.one("SELECT * FROM conversations WHERE id=?", (cid,))

    def add_event(self, conversation_id, kind, turn, data):
        seq = self.db.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM events WHERE conversation_id=?", (conversation_id,)).fetchone()[0]
        self.insert("events", {"conversation_id": conversation_id, "seq": seq, "kind": kind, "turn": turn, "data": data, "created": time.time()})
        return seq

    def events(self, conversation_id):
        return self.q("SELECT * FROM events WHERE conversation_id=? ORDER BY seq", (conversation_id,))

    def clear_conversation(self, conversation_id):
        for t in ("events", "calls", "judgments"):
            self.db.execute(f"DELETE FROM {t} WHERE conversation_id=?", (conversation_id,))

    def add_call(self, row):
        return self.insert("calls", {"created": time.time(), **row})

    def calls(self, conversation_id):
        return self.q("SELECT * FROM calls WHERE conversation_id=? ORDER BY id", (conversation_id,))

    def put_judgment(self, row):
        self.db.execute("DELETE FROM judgments WHERE conversation_id=? AND kind=? AND judge_id=?",
                        (row["conversation_id"], row["kind"], row["judge_id"]))
        return self.insert("judgments", {"created": time.time(), **row})

    def judgments(self, conversation_id=None, run_id=None):
        if conversation_id is not None:
            return self.q("SELECT * FROM judgments WHERE conversation_id=? ORDER BY id", (conversation_id,))
        return self.q("SELECT j.* FROM judgments j JOIN conversations c ON c.id=j.conversation_id WHERE c.run_id=? ORDER BY j.id", (run_id,))
