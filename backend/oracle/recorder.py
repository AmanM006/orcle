"""
ORACLE Recorder — SQLite flight recorder with SHA256 immutable ledger.
Every agent interaction creates a frame. Every frame is hashed and chained.
"""

import sqlite3
import hashlib
import json
import time
import uuid
from pathlib import Path
from typing import Optional, Any
from dataclasses import dataclass, asdict

import os
DB_PATH = Path("/tmp/oracle.db") if os.getenv("VERCEL") else Path(__file__).parent.parent.parent / "data" / "oracle.db"


@dataclass
class Frame:
    id: str
    session_id: str
    timestamp: float
    frame_type: str          # agent_thinking | tool_call | lobster_intercept | bad_decision | oracle_logged
    content: str
    tool_call: Optional[str]
    lobster_metadata: Optional[str]
    agent_reasoning_snapshot: Optional[str]


@dataclass
class Session:
    id: str
    scenario_id: int
    scenario_name: str
    started_at: float
    completed_at: Optional[float]
    bad_decision_timestamp: Optional[float]
    risk_summary: Optional[str]


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    """Initialize the database schema."""
    conn = _get_conn()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                scenario_id INTEGER NOT NULL,
                scenario_name TEXT NOT NULL,
                started_at REAL NOT NULL,
                completed_at REAL,
                bad_decision_timestamp REAL,
                risk_summary TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS frames (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                timestamp REAL NOT NULL,
                frame_type TEXT NOT NULL,
                content TEXT NOT NULL,
                tool_call TEXT,
                lobster_metadata TEXT,
                agent_reasoning_snapshot TEXT,
                FOREIGN KEY (session_id) REFERENCES sessions(id)
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_frames_session_ts
            ON frames (session_id, timestamp)
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                frame_id TEXT NOT NULL,
                timestamp REAL NOT NULL,
                hash TEXT NOT NULL,
                prev_hash TEXT NOT NULL
            )
        """)
    conn.close()


def create_session(scenario_id: int, scenario_name: str) -> str:
    """Create a new recording session and return its ID."""
    init_db()
    session_id = str(uuid.uuid4())
    started_at = time.time()
    conn = _get_conn()
    with conn:
        conn.execute(
            """INSERT INTO sessions (id, scenario_id, scenario_name, started_at)
               VALUES (?, ?, ?, ?)""",
            (session_id, scenario_id, scenario_name, started_at)
        )
    conn.close()
    return session_id


def complete_session(
    session_id: str,
    bad_decision_timestamp: Optional[float],
    risk_summary: str
) -> None:
    """Mark session as complete with risk metadata."""
    conn = _get_conn()
    with conn:
        conn.execute(
            """UPDATE sessions
               SET completed_at=?, bad_decision_timestamp=?, risk_summary=?
               WHERE id=?""",
            (time.time(), bad_decision_timestamp, risk_summary, session_id)
        )
    conn.close()


def record_frame(
    session_id: str,
    frame_type: str,
    content: str,
    metadata: Optional[dict[str, Any]] = None
) -> Frame:
    """
    Log an agent interaction frame, compute SHA256 hash, append to ledger.
    Returns the created Frame.
    """
    init_db()
    metadata = metadata or {}
    frame_id = str(uuid.uuid4())
    timestamp = time.time()
    tool_call = json.dumps(metadata.get("tool_call")) if metadata.get("tool_call") else None
    lobster_meta = json.dumps(metadata.get("lobster")) if metadata.get("lobster") else None
    reasoning = json.dumps(metadata.get("reasoning")) if metadata.get("reasoning") else None

    frame = Frame(
        id=frame_id,
        session_id=session_id,
        timestamp=timestamp,
        frame_type=frame_type,
        content=content,
        tool_call=tool_call,
        lobster_metadata=lobster_meta,
        agent_reasoning_snapshot=reasoning,
    )

    conn = _get_conn()
    with conn:
        conn.execute(
            """INSERT INTO frames
               (id, session_id, timestamp, frame_type, content,
                tool_call, lobster_metadata, agent_reasoning_snapshot)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                frame.id, frame.session_id, frame.timestamp,
                frame.frame_type, frame.content,
                frame.tool_call, frame.lobster_metadata,
                frame.agent_reasoning_snapshot
            )
        )

        # Build immutable ledger entry
        row = conn.execute(
            "SELECT hash FROM ledger ORDER BY id DESC LIMIT 1"
        ).fetchone()
        prev_hash = row["hash"] if row else "GENESIS"
        frame_data = json.dumps(asdict(frame), sort_keys=True)
        current_hash = hashlib.sha256(
            f"{prev_hash}:{frame_data}".encode()
        ).hexdigest()

        conn.execute(
            """INSERT INTO ledger (session_id, frame_id, timestamp, hash, prev_hash)
               VALUES (?, ?, ?, ?, ?)""",
            (session_id, frame_id, timestamp, current_hash, prev_hash)
        )
    conn.close()
    return frame


def get_timeline(session_id: str) -> list[dict]:
    """Return all frames for a session ordered by timestamp."""
    init_db()
    conn = _get_conn()
    rows = conn.execute(
        """SELECT f.*, l.hash, l.prev_hash
           FROM frames f
           LEFT JOIN ledger l ON l.frame_id = f.id
           WHERE f.session_id = ?
           ORDER BY f.timestamp ASC""",
        (session_id,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_frame_at(session_id: str, timestamp: float) -> Optional[dict]:
    """Return the frame nearest to the given timestamp."""
    init_db()
    conn = _get_conn()
    row = conn.execute(
        """SELECT f.*, l.hash
           FROM frames f
           LEFT JOIN ledger l ON l.frame_id = f.id
           WHERE f.session_id = ?
           ORDER BY ABS(f.timestamp - ?) ASC
           LIMIT 1""",
        (session_id, timestamp)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_session_context(session_id: str, up_to_timestamp: float) -> list[dict]:
    """Return all frames before a given timestamp (for Gemini context window)."""
    init_db()
    conn = _get_conn()
    rows = conn.execute(
        """SELECT f.*, l.hash
           FROM frames f
           LEFT JOIN ledger l ON l.frame_id = f.id
           WHERE f.session_id = ? AND f.timestamp <= ?
           ORDER BY f.timestamp ASC""",
        (session_id, up_to_timestamp)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_all_sessions() -> list[dict]:
    """Return all sessions for the ledger view."""
    init_db()
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM sessions ORDER BY started_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_session(session_id: str) -> Optional[dict]:
    """Return a single session by ID."""
    init_db()
    conn = _get_conn()
    row = conn.execute(
        "SELECT * FROM sessions WHERE id=?", (session_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None
