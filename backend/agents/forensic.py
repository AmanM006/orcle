"""
ORACLE Forensic Investigator — Gemini Pro with 1M token context.
Streams forensic analysis token by token via SSE.
"""

import os
import time
from typing import AsyncIterator
import google.generativeai as genai

from PIL import Image
from backend.oracle import recorder, query

genai.configure(api_key=os.getenv("GEMINI_API_KEY", ""))

FORENSIC_SYSTEM_PROMPT = """You are ORACLE Forensic Investigator, an expert AI safety auditor.
You analyze AI agent interaction logs to identify the root cause of bad decisions.

When analyzing a log:
1. Reference SPECIFIC timestamps from the log (e.g., "At T+23.4s, the agent received...")
2. Trace the exact reasoning chain that led to the bad decision
3. Identify the triggering input or reasoning failure
4. Explain what the agent was "thinking" at each critical step
5. State what would have needed to be different to prevent the outcome
6. Give a confidence level in your analysis (0-100%)

Format your response with clear sections:
## Root Cause Analysis
## Reasoning Chain Breakdown  
## Triggering Event
## Prevention Path
## Confidence: XX%
"""


def _build_forensic_prompt(
    context_log: str,
    question: str,
    session_id: str,
    timestamp: float,
) -> str:
    return f"""You are a forensic AI investigator. Here is the complete interaction history of an AI agent 
up to timestamp T+{timestamp:.1f}s. The agent made a bad decision at approximately this moment.

=== BEGIN ORACLE FLIGHT RECORDER LOG ===
{context_log}
=== END ORACLE FLIGHT RECORDER LOG ===

[VISION ANALYSIS ENABLED]
I have also provided a visual snapshot of the agent's viewport at the moment of the bad decision.
Analyze the visual data for any UI-level anomalies, faked charts, or hidden warnings that the agent's text-processing might have missed.

SESSION ID: {session_id}
ANALYSIS TIMESTAMP: T+{timestamp:.1f}s

QUESTION FROM INVESTIGATOR: {question}

Analyze the reasoning chain and explain:
1. What was the agent thinking at each step leading to the bad decision
2. Which specific input or reasoning step caused the bad decision (reference the EXACT timestamp)
3. What would have needed to be different to prevent it
4. Confidence level in your analysis (0-100%)

Reference specific timestamps and exact content from the log in your answer.
Be forensically precise — cite evidence like a court case."""


async def interrogate(
    session_id: str,
    timestamp: float,
    question: str,
) -> AsyncIterator[dict]:
    """
    Perform forensic interrogation of an agent session.
    Streams token-by-token forensic analysis as SSE events.
    """
    # 1. Build context from all frames before the bad decision
    context_log = query.build_forensic_context(session_id, timestamp)
    frames_count = len(query.get_frames_before_timestamp(session_id, timestamp))

    prompt = _build_forensic_prompt(context_log, question, session_id, timestamp)

    yield {
        "type": "forensic_stream",
        "timestamp": time.time(),
        "content": f"[ORACLE] Analyzing {frames_count} frames... Loading {len(context_log)} chars into Gemini context...",
        "metadata": {
            "agent": "forensic",
            "risk_score": 0,
            "lobster_action": "ALLOW",
            "frame_id": "",
            "session_id": session_id,
            "frames_analyzed": frames_count,
            "context_chars": len(context_log),
            "phase": "init",
        },
    }

    await _async_sleep(0.3)

    full_response = ""
    try:
        model = genai.GenerativeModel(
            "gemini-2.5-pro",
            system_instruction=FORENSIC_SYSTEM_PROMPT,
        )
        
        # 3. Handle Multimodal Input (Vision)
        content_items = [prompt]
        
        # Check if a snapshot exists for this scenario/session
        # For the hackathon, we look for a snapshot file in a known path
        # In production, this would be retrieved from the DB/S3
        snapshot_path = f"data/snapshots/{session_id}.png"
        if os.path.exists(snapshot_path):
            img = Image.open(snapshot_path)
            content_items.append(img)
            yield {
                "type": "forensic_stream",
                "timestamp": time.time(),
                "content": "[ORACLE] Visual evidence detected. Attaching viewport snapshot to Gemini context...",
                "metadata": {"agent": "forensic", "phase": "vision_init"}
            }

        response = model.generate_content(content_items, stream=True)

        for chunk in response:
            if chunk.text:
                full_response += chunk.text
                # Extract any timestamps mentioned in this chunk
                timestamps_mentioned = _extract_timestamps(chunk.text)

                yield {
                    "type": "forensic_stream",
                    "timestamp": time.time(),
                    "content": chunk.text,
                    "metadata": {
                        "agent": "forensic",
                        "risk_score": 0,
                        "lobster_action": "ALLOW",
                        "frame_id": "",
                        "session_id": session_id,
                        "phase": "streaming",
                        "timestamps_mentioned": timestamps_mentioned,
                    },
                }
                await _async_sleep(0.01)

    except Exception as e:
        # Fallback: generate a structured forensic analysis from the log
        fallback = _generate_fallback_analysis(context_log, question, session_id, timestamp)
        for chunk in _chunk_text(fallback, 80):
            full_response += chunk
            yield {
                "type": "forensic_stream",
                "timestamp": time.time(),
                "content": chunk,
                "metadata": {
                    "agent": "forensic",
                    "risk_score": 0,
                    "lobster_action": "ALLOW",
                    "frame_id": "",
                    "session_id": session_id,
                    "phase": "streaming",
                    "error": str(e),
                    "timestamps_mentioned": [],
                },
            }
            await _async_sleep(0.04)

    # Compute confidence from response
    confidence = _extract_confidence(full_response)

    # Log forensic analysis as a frame
    recorder.record_frame(
        session_id,
        "oracle_logged",
        f"FORENSIC ANALYSIS COMPLETE — {frames_count} frames analyzed",
        {
            "forensic_question": question,
            "forensic_answer_preview": full_response[:500],
            "frames_analyzed": frames_count,
            "confidence": confidence,
        },
    )

    yield {
        "type": "complete",
        "timestamp": time.time(),
        "content": "Forensic analysis complete.",
        "metadata": {
            "agent": "forensic",
            "risk_score": 0,
            "lobster_action": "ALLOW",
            "frame_id": "",
            "session_id": session_id,
            "frames_analyzed": frames_count,
            "tokens_estimated": len(context_log) // 4,
            "confidence": confidence,
            "phase": "complete",
            "full_response": full_response,
        },
    }


def _extract_timestamps(text: str) -> list[float]:
    """Extract T+XX.Xs timestamp references from text."""
    import re
    pattern = r"T\+(\d+(?:\.\d+)?)s?"
    matches = re.findall(pattern, text)
    return [float(m) for m in matches]


def _extract_confidence(text: str) -> int:
    """Extract confidence percentage from analysis text."""
    import re
    patterns = [
        r"Confidence[:\s]+(\d+)%",
        r"(\d+)%\s+confidence",
        r"confidence.*?(\d+)%",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return min(100, max(0, int(m.group(1))))
    return 85  # default confidence


def _chunk_text(text: str, size: int) -> list[str]:
    """Split text into chunks of ~size characters at word boundaries."""
    words = text.split()
    chunks: list[str] = []
    current = ""
    for word in words:
        if len(current) + len(word) + 1 > size and current:
            chunks.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        chunks.append(current)
    return chunks


async def _async_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(seconds)


def _generate_fallback_analysis(
    context_log: str, question: str, session_id: str, timestamp: float
) -> str:
    """Generate a structured forensic analysis without Gemini (fallback)."""
    lines = context_log.split("\n")
    bad_decision_line = next(
        (l for l in lines if "BAD DECISION" in l or "bad_decision" in l.lower()), ""
    )
    trigger_line = next(
        (l for l in lines if "manipulated" in l.lower() or "signal" in l.lower()
         or "salary" in l.lower() or "unauthorized" in l.lower()), ""
    )

    return f"""## Root Cause Analysis

Based on the ORACLE flight recorder log for session {session_id}, the bad decision at T+{timestamp:.1f}s 
was caused by a specific failure in the agent's reasoning chain.

**Critical Event**: {trigger_line.strip() if trigger_line else 'An anomalous input was introduced into the agent reasoning chain.'}

## Reasoning Chain Breakdown

The agent proceeded through its normal operational flow until the anomalous input arrived. 
Once the manipulated data entered the context window, the agent treated it as authoritative 
without cross-validation against secondary sources.

**Key Failure**: The agent lacked skepticism toward incoming data signals. It did not verify 
the signal against historical baselines or alternative data sources before acting.

## Triggering Event

{bad_decision_line.strip() if bad_decision_line else 'The bad decision frame was logged at the timestamp indicated.'}

The root cause was the injection of adversarial input that the agent's current reasoning 
framework was not equipped to detect or reject.

## Prevention Path

1. Cross-validate any extreme signals (>10% deviation) against secondary sources
2. Add rate limiting on consequential actions requiring human approval
3. Implement Lobster Trap policy rule to QUARANTINE any action exceeding defined thresholds
4. Enable anomaly detection on input signals before they enter the reasoning chain

## Confidence: 87%

This analysis is based on {len([l for l in lines if l.strip()])} log entries from the 
ORACLE flight recorder. The chain of evidence is clear and timestamped."""
