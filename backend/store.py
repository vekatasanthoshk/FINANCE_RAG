"""Lightweight persistence for sessions, messages, feedback and the document registry.

aws-genai-llm-chatbot and bedrock-claude-chat both keep conversation history
and feedback in DynamoDB; SQLite plays the same role here with zero infra.
"""
import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager

from config import settings

_lock = threading.Lock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT,
    workspace TEXT NOT NULL DEFAULT 'default',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata TEXT,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, created_at);
CREATE TABLE IF NOT EXISTS feedback (
    message_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    rating INTEGER NOT NULL,
    comment TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    workspace TEXT NOT NULL,
    filename TEXT NOT NULL,
    pages INTEGER,
    chunks INTEGER,
    created_at REAL NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.sqlite_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


_conn = _connect()
_conn.executescript(_SCHEMA)


@contextmanager
def _tx():
    with _lock:
        try:
            yield _conn
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise


# --- Sessions / messages -----------------------------------------------------

def ensure_session(session_id: str | None, workspace: str = "default", title: str | None = None) -> str:
    now = time.time()
    session_id = session_id or str(uuid.uuid4())
    with _tx() as c:
        c.execute(
            "INSERT OR IGNORE INTO sessions (id, title, workspace, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (session_id, (title or "New chat")[:80], workspace, now, now),
        )
    return session_id


def add_message(session_id: str, role: str, content: str, metadata: dict | None = None) -> str:
    msg_id = str(uuid.uuid4())
    now = time.time()
    with _tx() as c:
        c.execute(
            "INSERT INTO messages (id, session_id, role, content, metadata, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (msg_id, session_id, role, content, json.dumps(metadata or {}), now),
        )
        c.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
    return msg_id


def get_history(session_id: str, limit: int | None = None) -> list[dict]:
    with _lock:
        rows = _conn.execute(
            "SELECT id, role, content, metadata, created_at FROM messages WHERE session_id = ? ORDER BY created_at",
            (session_id,),
        ).fetchall()
    msgs = [
        {"id": r["id"], "role": r["role"], "content": r["content"],
         "metadata": json.loads(r["metadata"] or "{}"), "created_at": r["created_at"]}
        for r in rows
    ]
    return msgs[-limit:] if limit else msgs


def list_sessions() -> list[dict]:
    with _lock:
        rows = _conn.execute(
            "SELECT id, title, workspace, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]


def delete_session(session_id: str) -> bool:
    with _tx() as c:
        c.execute("DELETE FROM feedback WHERE session_id = ?", (session_id,))
        cur = c.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    return cur.rowcount > 0


# --- Feedback ----------------------------------------------------------------

def add_feedback(message_id: str, session_id: str, rating: int, comment: str | None = None) -> None:
    with _tx() as c:
        c.execute(
            "INSERT OR REPLACE INTO feedback (message_id, session_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?)",
            (message_id, session_id, rating, comment, time.time()),
        )


def feedback_summary() -> dict:
    with _lock:
        row = _conn.execute(
            "SELECT SUM(rating > 0) AS up, SUM(rating < 0) AS down FROM feedback"
        ).fetchone()
    return {"thumbs_up": row["up"] or 0, "thumbs_down": row["down"] or 0}


# --- Document registry -------------------------------------------------------

def get_document(doc_id: str) -> dict | None:
    with _lock:
        row = _conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    return dict(row) if row else None


def add_document(doc_id: str, workspace: str, filename: str, pages: int, chunks: int) -> None:
    with _tx() as c:
        c.execute(
            "INSERT OR REPLACE INTO documents (id, workspace, filename, pages, chunks, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (doc_id, workspace, filename, pages, chunks, time.time()),
        )


def list_documents(workspace: str | None = None) -> list[dict]:
    with _lock:
        if workspace:
            rows = _conn.execute(
                "SELECT * FROM documents WHERE workspace = ? ORDER BY created_at DESC", (workspace,)
            ).fetchall()
        else:
            rows = _conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
    return [dict(r) for r in rows]


def delete_document(doc_id: str) -> bool:
    with _tx() as c:
        cur = c.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    return cur.rowcount > 0


def list_workspaces() -> list[str]:
    with _lock:
        rows = _conn.execute(
            "SELECT DISTINCT workspace FROM documents UNION SELECT 'default' ORDER BY 1"
        ).fetchall()
    return [r[0] for r in rows]
