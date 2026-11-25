"""Durable SQLite event log, budget reservations, signals and command queue."""
from __future__ import annotations
import json
import sqlite3
import time
from contextlib import contextmanager
from .config import home

SCHEMA = '''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, level TEXT NOT NULL, kind TEXT NOT NULL, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, signal TEXT NOT NULL, confidence REAL NOT NULL, explanation TEXT NOT NULL, metadata TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS slots (slot TEXT PRIMARY KEY, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ledger (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, reserve_jpy REAL NOT NULL, actual_jpy REAL, input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS commands (id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, result TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
'''


class Store:
    def __init__(self, path=None):
        self.path = str(path or home() / 'fxii.sqlite3')
        from pathlib import Path
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=15)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def event(self, level: str, kind: str, message: str):
        with self.connect() as db:
            db.execute('INSERT INTO events(at,level,kind,message) VALUES(?,?,?,?)', (time.time(), level, kind, message[:1500]))

    def events(self, limit=60):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT * FROM events ORDER BY id DESC LIMIT ?', (limit,))]

    def put_decision(self, kind, signal, confidence, explanation, metadata):
        with self.connect() as db:
            db.execute('INSERT INTO decisions(at,kind,signal,confidence,explanation,metadata) VALUES(?,?,?,?,?,?)',
                       (time.time(), kind, signal, confidence, explanation[:1200], json.dumps(metadata, ensure_ascii=False)))

    def latest_decision(self, kind):
        with self.connect() as db:
            x = db.execute('SELECT * FROM decisions WHERE kind=? ORDER BY id DESC LIMIT 1', (kind,)).fetchone()
            return dict(x) if x else None

    def decisions(self, limit=50):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT * FROM decisions ORDER BY id DESC LIMIT ?', (limit,))]

    def take_slot(self, slot):
        with self.connect() as db:
            row = db.execute('INSERT OR IGNORE INTO slots(slot,at) VALUES (?,?)', (slot, time.time()))
            return row.rowcount == 1

    def get(self, key, fallback=None):
        with self.connect() as db:
            x = db.execute('SELECT value FROM kv WHERE key=?', (key,)).fetchone()
            return x['value'] if x else fallback

    def set(self, key, value):
        with self.connect() as db:
            db.execute('INSERT INTO kv(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (key, str(value)))

    def month_spent(self, month_prefix):
        with self.connect() as db:
            row = db.execute('SELECT COALESCE(SUM(COALESCE(actual_jpy,reserve_jpy)),0) as total FROM ledger WHERE strftime("%Y-%m", at, "unixepoch", "+9 hours")=?', (month_prefix,)).fetchone()
            return float(row['total'])

    def reserve(self, kind, amount, budget, month_prefix):
        # BEGIN IMMEDIATE makes the check + reservation atomic across processes.
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            used = float(db.execute('SELECT COALESCE(SUM(COALESCE(actual_jpy,reserve_jpy)),0) FROM ledger WHERE strftime("%Y-%m",at,"unixepoch","+9 hours")=?', (month_prefix,)).fetchone()[0])
            if used + amount > budget:
                return None
            return db.execute('INSERT INTO ledger(at,kind,reserve_jpy,status) VALUES(?,?,?,?)', (time.time(), kind, amount, 'reserved')).lastrowid

    def settle(self, id, cost, input_tokens, output_tokens, status):
        with self.connect() as db:
            db.execute('UPDATE ledger SET actual_jpy=?,input_tokens=?,output_tokens=?,status=? WHERE id=?',
                       (cost, input_tokens, output_tokens, status, id))

    def pending(self):
        with self.connect() as db:
            row = db.execute("SELECT * FROM commands WHERE status='pending' ORDER BY id LIMIT 1").fetchone()
            return dict(row) if row else None

    def command(self, kind, payload):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM commands WHERE status='pending' LIMIT 1").fetchone():
                raise RuntimeError('Prior order still pending; fail closed until ack is received')
            # Millisecond UTC IDs survive database reinitialization and are exactly representable
            # by MT4 terminal global-variable doubles for many decades.
            latest=int(db.execute('SELECT COALESCE(MAX(id),0) FROM commands').fetchone()[0])
            id=max(int(time.time()*1000),latest+1)
            db.execute('INSERT INTO commands(id,at,kind,payload,status) VALUES(?,?,?,?,?)',
                       (id,time.time(),kind,json.dumps(payload),'pending'))
            return id

    def finish_command(self, id, result, success):
        with self.connect() as db:
            db.execute('UPDATE commands SET status=?, result=? WHERE id=? AND status="pending"',
                       ('done' if success else 'rejected', result[:1000], id))

    def commands(self, limit=40):
        with self.connect() as db:
            return [dict(x) for x in db.execute('SELECT * FROM commands ORDER BY id DESC LIMIT ?', (limit,))]
