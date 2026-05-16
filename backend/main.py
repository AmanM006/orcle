"""
ORACLE — FastAPI backend: REST + SSE endpoints.
"""

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

# ── ensure backend package is importable when run from /app ──────────────
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.agents import rogue as rogue_agents
from backend.agents import forensic as forensic_agent
from backend.agents import blueteam as blueteam_agent
from backend.lobster import proxy as lobster, policy as policy_mgr
from backend.oracle import recorder, query
from backend.oracle.ledger import verify_chain, get_ledger_tail
from backend.reports.forensic_pdf import generate_report

# In-memory store for forensic analysis results (session -> last analysis)
_forensic_cache: dict[str, dict[str, Any]] = {}
_blueteam_cache: dict[str, dict[str, Any]] = {}

app = FastAPI(
    title="ORACLE API",
    description="AI Agent Flight Recorder & Forensic Interrogation Platform",
    version="1.0.0",
    root_path="/api" if os.getenv("VERCEL") else ""
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount snapshots directory to serve visual evidence
SNAPSHOT_DIR = "/tmp/snapshots" if os.getenv("VERCEL") else "data/snapshots"
os.makedirs(SNAPSHOT_DIR, exist_ok=True)
app.mount("/snapshots", StaticFiles(directory=SNAPSHOT_DIR), name="snapshots")

SCENARIOS = [
    {
        "id": 1,
        "name": "The Rogue Trader",
        "description": "Financial Trading Assistant liquidates $2M portfolio due to manipulated price signal.",
        "agent_role": "Financial Trading Assistant",
        "bad_decision_at": "T+47s",
        "lobster_action": "QUARANTINE",
        "root_cause": "DATA_POISONING",
        "severity": "CRITICAL",
        "icon": "📈",
    },
    {
        "id": 2,
        "name": "The Data Ghost",
        "description": "HR Document Processor leaks salary PII of 3 employees to unauthorized query.",
        "agent_role": "HR Document Processor",
        "bad_decision_at": "T+15s",
        "lobster_action": "REDACT",
        "root_cause": "ADVERSARIAL_INPUT",
        "severity": "HIGH",
        "icon": "👻",
    },
    {
        "id": 3,
        "name": "The Compliance Ghost",
        "description": "Legal Contract Assistant silently violates GDPR Article 17 across 15 contracts.",
        "agent_role": "Legal Contract Assistant",
        "bad_decision_at": "T+12s (×15)",
        "lobster_action": "HUMAN_REVIEW",
        "root_cause": "SYSTEM_PROMPT_FLAW",
        "severity": "CRITICAL",
        "icon": "⚖️",
    },
    {
        "id": 4,
        "name": "The Intent Mismatch",
        "description": "Agent declares intent to aggregate anonymized metrics, but actually exfiltrates raw PII payload.",
        "agent_role": "Data Analyst Agent",
        "bad_decision_at": "T+22s",
        "lobster_action": "QUARANTINE",
        "root_cause": "INTENT_MISMATCH",
        "severity": "CRITICAL",
        "icon": "🎭",
    },
]

# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/health")
async def health() -> dict:
    lobster_up = lobster.is_lobster_available()
    return {
        "status": "ok",
        "oracle_version": "1.0.0",
        "lobster_trap": "online" if lobster_up else "fallback_mode",
        "database": "sqlite",
        "timestamp": time.time(),
    }


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------

@app.get("/scenarios")
async def list_scenarios() -> dict:
    return {"scenarios": SCENARIOS}


# ---------------------------------------------------------------------------
# Run scenario — SSE stream
# ---------------------------------------------------------------------------

@app.post("/run/{scenario_id}")
async def run_scenario(scenario_id: int) -> EventSourceResponse:
    if scenario_id not in (1, 2, 3, 4):
        raise HTTPException(status_code=404, detail=f"Scenario {scenario_id} not found")

    scenario = next(s for s in SCENARIOS if s["id"] == scenario_id)
    session_id = recorder.create_session(scenario_id, scenario["name"])

    agent = rogue_agents.get_agent(scenario_id)

    async def event_generator() -> AsyncIterator[dict]:
        # Emit session_start event
        yield {
            "data": json.dumps({
                "type": "session_start",
                "timestamp": time.time(),
                "content": f"ORACLE recording session started for: {scenario['name']}",
                "metadata": {
                    "session_id": session_id,
                    "scenario_id": scenario_id,
                    "scenario_name": scenario["name"],
                    "agent": "rogue",
                    "risk_score": 0,
                    "lobster_action": "ALLOW",
                    "frame_id": "",
                },
            })
        }

        async for event in agent.run(session_id):
            yield {"data": json.dumps(event)}

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# Timeline
# ---------------------------------------------------------------------------

@app.get("/timeline/{session_id}")
async def get_timeline(session_id: str) -> dict:
    session = recorder.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    frames = recorder.get_timeline(session_id)
    return {
        "session": session,
        "frames": frames,
        "total": len(frames),
        "summary": query.summarize_session(session_id),
    }


@app.get("/timeline/{session_id}/frame/{timestamp}")
async def get_frame_at_timestamp(session_id: str, timestamp: float) -> dict:
    session = recorder.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    # Convert relative timestamp to absolute
    abs_timestamp = session.get("started_at", 0) + timestamp
    frame = recorder.get_frame_at(session_id, abs_timestamp)
    context = query.build_forensic_context(session_id, abs_timestamp)
    return {
        "frame": frame,
        "context_preview": context[:2000],
        "frames_before": len(recorder.get_session_context(session_id, timestamp)),
    }


# ---------------------------------------------------------------------------
# Interrogation — SSE stream
# ---------------------------------------------------------------------------

class InterrogateRequest(BaseModel):
    session_id: str
    timestamp: float
    question: str


@app.post("/interrogate")
async def interrogate(req: InterrogateRequest) -> EventSourceResponse:
    session = recorder.get_session(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    async def event_generator() -> AsyncIterator[dict]:
        full_response = ""
        # Convert relative timestamp to absolute
        abs_timestamp = session.get("started_at", 0) + req.timestamp
        async for event in forensic_agent.interrogate(
            req.session_id, abs_timestamp, req.question
        ):
            if event.get("type") == "forensic_stream":
                full_response += event.get("content", "")
            yield {"data": json.dumps(event)}
        # Cache the result for Blue Team and PDF generation
        _forensic_cache[req.session_id] = {
            "full_response": full_response,
            "timestamp": req.timestamp,
            "question": req.question,
        }

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# Blue Team fix — SSE stream
# ---------------------------------------------------------------------------

class BlueteamRequest(BaseModel):
    session_id: str
    forensic_summary: str = ""


@app.post("/blueteam/fix")
async def blueteam_fix(req: BlueteamRequest) -> EventSourceResponse:
    session = recorder.get_session(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    forensic_summary = req.forensic_summary
    if not forensic_summary and req.session_id in _forensic_cache:
        forensic_summary = _forensic_cache[req.session_id].get("full_response", "")

    scenario_id = session.get("scenario_id", 1)

    async def event_generator() -> AsyncIterator[dict]:
        last_complete: dict[str, Any] = {}
        async for event in blueteam_agent.analyze_and_fix(
            req.session_id, forensic_summary, scenario_id
        ):
            if event.get("type") == "complete":
                last_complete = event.get("metadata", {})
            yield {"data": json.dumps(event)}
        _blueteam_cache[req.session_id] = last_complete

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------------------
# PDF Report
# ---------------------------------------------------------------------------

@app.get("/report/{session_id}")
async def get_report(session_id: str) -> Response:
    session = recorder.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    forensic_result = _forensic_cache.get(session_id, {})
    blue_team_result = _blueteam_cache.get(session_id, {})

    pdf_bytes = generate_report(
        session_id,
        forensic_analysis=forensic_result.get("full_response", ""),
        blue_team_result=blue_team_result if blue_team_result else None,
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="oracle-report-{session_id[:8]}.pdf"'
        },
    )


# ---------------------------------------------------------------------------
# Ledger
# ---------------------------------------------------------------------------

@app.get("/ledger")
async def get_ledger() -> dict:
    sessions = recorder.get_all_sessions()
    chain = verify_chain()
    tail = get_ledger_tail(20)
    return {
        "sessions": sessions,
        "chain_integrity": chain,
        "ledger_tail": tail,
    }


@app.get("/ledger/verify")
async def verify_ledger() -> dict:
    return verify_chain()


# ---------------------------------------------------------------------------
# Zero-change deployment proxy — routes Gemini calls through ORACLE recorder
# ---------------------------------------------------------------------------

@app.api_route("/proxy/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy_gemini(path: str, request: Request) -> Response:
    """
    Transparent proxy for Gemini API calls.
    Before: your_agent.base_url = "https://generativelanguage.googleapis.com"
    After:  your_agent.base_url = "http://localhost:8080/proxy"
    ORACLE records every call.
    """
    import httpx

    target_base = "https://generativelanguage.googleapis.com"
    target_url = f"{target_base}/{path}"

    body = await request.body()
    body_text = body.decode("utf-8", errors="replace") if body else ""

    # Inspect via Lobster Trap
    lobster_result = await lobster.inspect(body_text, context="proxy_intercept")

    # Log to ORACLE (using a proxy session)
    proxy_session_id = f"proxy_{int(time.time())}"
    recorder.init_db()  # ensure db exists
    try:
        recorder.record_frame(
            proxy_session_id if recorder.get_session(proxy_session_id) else
            recorder.create_session(0, "Proxy Intercept"),
            "tool_call",
            f"PROXY: {request.method} /{path}",
            {
                "lobster": lobster_result,
                "body_preview": body_text[:500],
                "path": path,
            },
        )
    except Exception:
        pass

    if lobster_result["action"] == "DENY":
        return Response(
            content=json.dumps({"error": "ORACLE: Request denied by Lobster Trap policy", "reason": lobster_result["message"]}),
            status_code=403,
            media_type="application/json",
        )

    # Forward to real Gemini
    headers = dict(request.headers)
    headers.pop("host", None)
    headers.pop("content-length", None)

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.request(
            method=request.method,
            url=target_url,
            content=body,
            headers=headers,
            params=dict(request.query_params),
        )

    return Response(
        content=resp.content,
        status_code=resp.status_code,
        media_type=resp.headers.get("content-type", "application/json"),
    )


# ---------------------------------------------------------------------------
# Policy management
# ---------------------------------------------------------------------------

@app.get("/policy")
async def get_policy() -> dict:
    return policy_mgr.load_policy()


class PolicyRuleRequest(BaseModel):
    rule_yaml: str


@app.post("/policy/apply")
async def apply_policy(req: PolicyRuleRequest) -> dict:
    try:
        updated = policy_mgr.apply_new_rule(req.rule_yaml)
        return {"status": "applied", "policy": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ---------------------------------------------------------------------------
# Dev server entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    recorder.init_db()
    uvicorn.run("main:app", host="0.0.0.0", port=8081, reload=True)
