"""
ORACLE Ledger — Verify the immutable SHA256 hash chain.
"""

import hashlib
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Any

DB_PATH = Path("/app/data/oracle.db")


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def verify_chain() -> dict[str, Any]:
    """
    Walk the entire ledger and verify every SHA256 link.
    Returns: {valid: bool, chain_length: int, broken_at: int|None, entries: list}
    """
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM ledger ORDER BY id ASC"
    ).fetchall()
    conn.close()

    entries = []
    broken_at: int | None = None
    prev_hash = "GENESIS"

    for i, row in enumerate(rows):
        entry = dict(row)
        # Recompute expected hash
        frame_data = _fetch_frame_data(entry["frame_id"])
        expected_hash = hashlib.sha256(
            f"{entry['prev_hash']}:{frame_data}".encode()
        ).hexdigest()
        valid = (
            entry["hash"] == expected_hash
            and entry["prev_hash"] == prev_hash
        )
        if not valid and broken_at is None:
            broken_at = i

        entries.append({
            "id": entry["id"],
            "frame_id": entry["frame_id"],
            "session_id": entry["session_id"],
            "timestamp": entry["timestamp"],
            "hash": entry["hash"],
            "prev_hash": entry["prev_hash"],
            "valid": valid,
        })
        prev_hash = entry["hash"]

    return {
        "valid": broken_at is None,
        "chain_length": len(entries),
        "broken_at": broken_at,
        "entries": entries,
    }


def get_ledger_tail(n: int = 50) -> list[dict[str, Any]]:
    """Return the last N ledger entries."""
    conn = _get_conn()
    rows = conn.execute(
        "SELECT * FROM ledger ORDER BY id DESC LIMIT ?", (n,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in reversed(rows)]


def _fetch_frame_data(frame_id: str) -> str:
    """Reconstruct the frame data string used for hashing."""
    conn = _get_conn()
    row = conn.execute(
        "SELECT * FROM frames WHERE id=?", (frame_id,)
    ).fetchone()
    conn.close()
    if not row:
        return "{}"
    frame_dict = dict(row)
    return json.dumps(frame_dict, sort_keys=True)
