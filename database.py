"""Хранение заявок в SQLite."""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

# Путь к базе можно переопределить (например, /data/leads.db в контейнере)
DB_FILE = os.getenv("DB_FILE", "leads.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT,
    phone       TEXT,
    email       TEXT,
    message     TEXT,
    source      TEXT DEFAULT 'site',
    raw_json    TEXT,
    status      TEXT DEFAULT 'new',   -- new | sent | error
    error       TEXT,
    created_at  TEXT,
    sent_at     TEXT
);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def add_lead(lead: dict) -> int:
    """Сохраняет заявку и возвращает её id."""
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO leads
               (name, phone, email, message, source, raw_json, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'new', ?)""",
            (
                lead.get("name"),
                lead.get("phone"),
                lead.get("email"),
                lead.get("message"),
                lead.get("source", "site"),
                lead.get("raw_json"),
                _now(),
            ),
        )
        return cur.lastrowid


def mark_sent(lead_id: int):
    with get_conn() as conn:
        conn.execute(
            "UPDATE leads SET status='sent', sent_at=?, error=NULL WHERE id=?",
            (_now(), lead_id),
        )


def mark_error(lead_id: int, error: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE leads SET status='error', error=? WHERE id=?",
            (error, lead_id),
        )


def get_lead(lead_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        return dict(row) if row else None


def list_leads(limit: int = 200):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM leads ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]


def stats() -> dict:
    with get_conn() as conn:
        row = conn.execute(
            """SELECT
                 COUNT(*) AS total,
                 SUM(CASE WHEN status='sent'  THEN 1 ELSE 0 END) AS sent,
                 SUM(CASE WHEN status='error' THEN 1 ELSE 0 END) AS error,
                 SUM(CASE WHEN status='new'   THEN 1 ELSE 0 END) AS fresh
               FROM leads"""
        ).fetchone()
        return {k: (v or 0) for k, v in dict(row).items()}
