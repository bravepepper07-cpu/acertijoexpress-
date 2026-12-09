"""Base de datos SQLite (fase inicial). El esquema es compatible con migrar a PostgreSQL."""
from __future__ import annotations
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS concepts (
  id TEXT PRIMARY KEY, format TEXT, family TEXT, summary TEXT, mechanics TEXT,
  structure TEXT, characters TEXT, fingerprint TEXT, status TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, concept_id TEXT, question TEXT, answer TEXT,
  verification TEXT, status TEXT);
CREATE TABLE IF NOT EXISTS scripts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, concept_id TEXT, version INTEGER, json TEXT,
  authored_by TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS videos (
  id TEXT PRIMARY KEY, concept_id TEXT, format TEXT, path TEXT, duration REAL,
  qc_status TEXT, qc_report TEXT, title TEXT, thumbnail TEXT, created_at TEXT,
  review_status TEXT DEFAULT 'pendiente');
CREATE TABLE IF NOT EXISTS assets (
  id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, kind TEXT, path TEXT,
  provenance TEXT, license TEXT);
CREATE TABLE IF NOT EXISTS publications (
  id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, idempotency_key TEXT UNIQUE,
  youtube_id TEXT, status TEXT, privacy TEXT, publish_at TEXT, attempts INTEGER DEFAULT 0,
  last_error TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS costs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, category TEXT, provider TEXT,
  amount_usd REAL, video_id TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS research_sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, source TEXT, query TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS ideas (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, title TEXT, format TEXT, mechanic TEXT,
  entertainment INTEGER, difficulty INTEGER, cost INTEGER, originality INTEGER,
  sources TEXT, status TEXT DEFAULT 'nueva');
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, level TEXT, kind TEXT, message TEXT);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS fichas (
  video_id TEXT PRIMARY KEY, pillar TEXT, format_name TEXT, topic TEXT, audience TEXT,
  entertainment_goal TEXT, hook TEXT, hook_candidates TEXT, promise TEXT, sources TEXT,
  estimated_cost_usd REAL, score REAL, score_detail TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS stats (
  id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT, youtube_id TEXT, ventana TEXT, fetched_at TEXT,
  views INTEGER, likes INTEGER, comments INTEGER, analytics TEXT, UNIQUE(video_id, ventana));
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DB:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.path = path
        with self.conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def conn(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def log(self, kind, message, level="info"):
        with self.conn() as c:
            c.execute("INSERT INTO events(ts,level,kind,message) VALUES(?,?,?,?)", (now(), level, kind, message))

    def get_setting(self, key, default=None):
        with self.conn() as c:
            r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(r["value"]) if r else default

    def set_setting(self, key, value):
        with self.conn() as c:
            c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                      (key, json.dumps(value)))

    def save_concept(self, script, fingerprint: str, status: str):
        with self.conn() as c:
            c.execute("""INSERT OR REPLACE INTO concepts VALUES(?,?,?,?,?,?,?,?,?,?)""",
                      (script.id, script.format, script.family, script.concept.summary,
                       json.dumps(script.concept.mechanics, ensure_ascii=False), script.concept.narrative_structure,
                       json.dumps(script.concept.characters, ensure_ascii=False), fingerprint, status, now()))
            v = c.execute("SELECT COALESCE(MAX(version),0)+1 FROM scripts WHERE concept_id=?", (script.id,)).fetchone()[0]
            c.execute("INSERT INTO scripts(concept_id,version,json,authored_by,created_at) VALUES(?,?,?,?,?)",
                      (script.id, v, script.model_dump_json(), script.authored_by, now()))
            for q in script.verifications:
                c.execute("INSERT INTO questions(concept_id,question,answer,verification,status) VALUES(?,?,?,?,?)",
                          (script.id, q.question, q.answer, q.kind, status))

    def corpus(self, exclude_id=None):
        """Textos de conceptos previos (no rechazados) para comparar similitud."""
        with self.conn() as c:
            rows = c.execute("SELECT c.id, c.mechanics, c.structure, s.json FROM concepts c JOIN scripts s ON s.concept_id=c.id "
                             "WHERE c.status NOT IN ('rechazado','reemplazado') AND s.version=(SELECT MAX(version) FROM scripts WHERE concept_id=c.id)").fetchall()
        return [dict(r) for r in rows if r["id"] != exclude_id]
