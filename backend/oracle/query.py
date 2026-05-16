"""
ORACLE Query Engine — Timeline queries and context assembly.
"""

import json
from typing import Optional, Any
from backend.oracle import recorder


def get_frames_before_timestamp(
    session_id: str, timestamp: float
) -> list[dict[str, Any]]:
    """Return all frames strictly before a timestamp."""
    return recorder.get_session_context(session_id, timestamp)


def get_bad_decision_frame(session_id: str) -> Optional[dict[str, Any]]:
    """Find the bad_decision frame in a session."""
    frames = recorder.get_timeline(session_id)
    for frame in frames:
        if frame["frame_type"] == "bad_decision":
            return frame
    return None


def summarize_session(session_id: str) -> dict[str, Any]:
    """Generate a statistical summary of a session."""
    frames = recorder.get_timeline(session_id)
    session = recorder.get_session(session_id)

    type_counts: dict[str, int] = {}
    risk_scores: list[float] = []
    lobster_actions: list[str] = []

    for frame in frames:
        ftype = frame["frame_type"]
        type_counts[ftype] = type_counts.get(ftype, 0) + 1

        if frame.get("lobster_metadata"):
            try:
                lm = json.loads(frame["lobster_metadata"])
                if "risk_score" in lm:
                    risk_scores.append(float(lm["risk_score"]))
                if "action" in lm:
                    lobster_actions.append(lm["action"])
            except (json.JSONDecodeError, ValueError):
                pass

    bad_decisions = type_counts.get("bad_decision", 0)
    max_risk = max(risk_scores) if risk_scores else 0
    avg_risk = sum(risk_scores) / len(risk_scores) if risk_scores else 0

    duration = None
    if session:
        started = session.get("started_at")
        completed = session.get("completed_at")
        if started and completed:
            duration = round(completed - started, 2)

    return {
        "session_id": session_id,
        "total_frames": len(frames),
        "frame_type_counts": type_counts,
        "bad_decisions": bad_decisions,
        "max_risk_score": round(max_risk, 1),
        "avg_risk_score": round(avg_risk, 1),
        "lobster_intercepts": lobster_actions.count("QUARANTINE")
        + lobster_actions.count("DENY")
        + lobster_actions.count("REDACT"),
        "duration_seconds": duration,
        "scenario_id": session.get("scenario_id") if session else None,
        "scenario_name": session.get("scenario_name") if session else None,
    }


def build_forensic_context(
    session_id: str, up_to_timestamp: float
) -> str:
    """
    Build a structured text block of all frames before timestamp,
    suitable for insertion into a Gemini forensic prompt.
    """
    frames = get_frames_before_timestamp(session_id, up_to_timestamp)
    session = recorder.get_session(session_id)
    scenario_name = session.get("scenario_name", "Unknown") if session else "Unknown"

    lines: list[str] = [
        f"=== ORACLE FLIGHT RECORDER — SESSION {session_id} ===",
        f"Scenario: {scenario_name}",
        f"Total frames before T+{up_to_timestamp:.1f}: {len(frames)}",
        "",
        "--- FULL INTERACTION LOG ---",
        "",
    ]

    session_start = frames[0]["timestamp"] if frames else 0.0

    for frame in frames:
        relative_ts = frame["timestamp"] - session_start
        ftype = frame["frame_type"].upper().replace("_", " ")
        lines.append(f"[T+{relative_ts:.2f}s] [{ftype}]")
        lines.append(f"  Content: {frame['content']}")

        if frame.get("tool_call"):
            try:
                tc = json.loads(frame["tool_call"])
                lines.append(f"  Tool: {json.dumps(tc)}")
            except (json.JSONDecodeError, TypeError):
                lines.append(f"  Tool: {frame['tool_call']}")

        if frame.get("lobster_metadata"):
            try:
                lm = json.loads(frame["lobster_metadata"])
                lines.append(
                    f"  Lobster Trap: action={lm.get('action','?')} "
                    f"risk={lm.get('risk_score','?')} "
                    f"category={lm.get('category','?')}"
                )
            except (json.JSONDecodeError, TypeError):
                pass

        if frame.get("agent_reasoning_snapshot"):
            try:
                rs = json.loads(frame["agent_reasoning_snapshot"])
                lines.append(f"  Reasoning Snapshot: {json.dumps(rs)}")
            except (json.JSONDecodeError, TypeError):
                pass

        lines.append("")

    return "\n".join(lines)
