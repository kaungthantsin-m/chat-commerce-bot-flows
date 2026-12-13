"""SQLite helpers and the schema. Production shares these tables with an admin portal."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

from bot import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS flows (            -- one open conversation flow per chat: which flow, which step, its data
  sender TEXT PRIMARY KEY, flow TEXT NOT NULL, step TEXT NOT NULL, data TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen (mid TEXT PRIMARY KEY, at TEXT NOT NULL);   -- webhook redeliveries
CREATE TABLE IF NOT EXISTS accounts (         -- streaming accounts; sender = "fb:<id>" / "tg:<id>"
  username TEXT PRIMARY KEY, sender TEXT NOT NULL, plan TEXT NOT NULL, end_at TEXT NOT NULL, media_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (        -- one staff card per order; status pending -> processing -> approved|rejected|failed|superseded
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, sender TEXT NOT NULL, username TEXT NOT NULL, password TEXT,
  plan TEXT NOT NULL, days INTEGER NOT NULL, amount INTEGER NOT NULL, image_url TEXT,
  status TEXT NOT NULL DEFAULT 'pending', card_id INTEGER, handled_at TEXT, handled_by TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS handled_callbacks (idem_key TEXT PRIMARY KEY, at TEXT NOT NULL, action TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, at TEXT NOT NULL, sender TEXT, kind TEXT NOT NULL, payload TEXT);
"""

MMT = timezone(timedelta(hours=6, minutes=30))   # customers read Myanmar time


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(d: datetime | None = None) -> str:
    return (d or now()).isoformat(timespec="seconds")


def parse(s: str) -> datetime:
    return datetime.fromisoformat(s)


def mmt(s: str) -> str:
    return parse(s).astimezone(MMT).strftime("%-d %b %Y, %-I:%M %p")


def connect() -> sqlite3.Connection:
    con = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)   # autocommit
    con.row_factory = sqlite3.Row
    return con


def init() -> None:
    with connect() as con:
        con.executescript(SCHEMA)


def one(sql, args=()):
    with connect() as con:
        r = con.execute(sql, args).fetchone()
    return dict(r) if r else None


def all_(sql, args=()):
    with connect() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def run(sql, args=()) -> int:
    """Execute; returns the number of rows changed (the compare-and-set checks read it)."""
    with connect() as con:
        return con.execute(sql, args).rowcount


def insert(sql, args=()) -> int:
    with connect() as con:
        return con.execute(sql, args).lastrowid


def log(sender, kind, payload=None):
    insert("INSERT INTO events (at, sender, kind, payload) VALUES (?, ?, ?, ?)",
           (iso(), sender, kind, json.dumps(payload or {}, ensure_ascii=False)))


def last_event(sender, kind):
    r = one("SELECT at, payload FROM events WHERE sender = ? AND kind = ? ORDER BY id DESC LIMIT 1", (sender, kind))
    return (parse(r["at"]), json.loads(r["payload"])) if r else (None, None)
