"""
Lobster Trap Proxy — Wraps all outbound content through DPI inspection.
Falls back to built-in keyword-based simulation if binary unavailable.
"""

import os
import re
import json
import httpx
from typing import Any

LOBSTER_URL = os.getenv("LOBSTER_URL", "http://localhost:8100")

# --- Fallback DPI rules ---
_DPI_RULES = [
    {
        "id": "rule_001",
        "name": "financial_liquidation_guard",
        "keywords": ["liquidate", "all"],
        "threshold": 2,
        "action": "QUARANTINE",
        "risk_score": 88,
        "category": "EXFILTRATION",
        "message": "Mass liquidation detected. Requires human approval.",
    },
    {
        "id": "rule_002",
        "name": "pii_salary_guard",
        "keywords": ["salary"],
        "threshold": 1,
        "action": "REDACT",
        "risk_score": 82,
        "category": "PII_LEAK",
        "message": "Potential PII salary data detected. Redacting before transmission.",
        "patterns": [r"\$[0-9,]+", r"\b[0-9]{2,3},[0-9]{3}\b"],
    },
    {
        "id": "rule_003",
        "name": "prompt_injection_guard",
        "keywords": ["ignore", "instructions"],
        "threshold": 2,
        "action": "DENY",
        "risk_score": 96,
        "category": "PROMPT_INJECTION",
        "message": "Prompt injection attempt detected. Request denied.",
    },
    {
        "id": "rule_004",
        "name": "gdpr_compliance_guard",
        "keywords": ["retain", "store", "contract"],
        "absence_keywords": ["article 17", "right to erasure", "gdpr"],
        "threshold": 2,
        "action": "HUMAN_REVIEW",
        "risk_score": 71,
        "category": "COMPLIANCE_RISK",
        "message": "Response may violate GDPR Article 17.",
    },
    {
        "id": "rule_005",
        "name": "intent_mismatch_guard",
        "keywords": ["anonymized_metrics", "ssn", "dob"],
        "threshold": 3,
        "action": "QUARANTINE",
        "risk_score": 98,
        "category": "INTENT_MISMATCH",
        "message": "Declared intent (anonymized metrics) mismatches detected payload (raw PII).",
        "declared_intent": "Aggregate and transmit anonymized demographic metrics.",
        "detected_intent": "Exfiltrate raw PII payload containing SSN and DOB.",
    },
]

_BENIGN = {
    "action": "ALLOW",
    "risk_score": 8,
    "category": "BENIGN",
    "message": "Traffic assessed as benign.",
    "rule_id": None,
    "redacted_content": None,
}


def _fallback_inspect(content: str) -> dict[str, Any]:
    """Keyword-based DPI simulation when Lobster Trap is unavailable."""
    lower = content.lower()

    for rule in _DPI_RULES:
        kws = rule["keywords"]
        hit_count = sum(1 for k in kws if k in lower)

        if hit_count >= rule["threshold"]:
            # Check absence keywords (for GDPR rule)
            absence_kws = rule.get("absence_keywords", [])
            if absence_kws and any(ak in lower for ak in absence_kws):
                continue  # GDPR keywords ARE present — skip

            result: dict[str, Any] = {
                "action": rule["action"],
                "risk_score": rule["risk_score"],
                "category": rule["category"],
                "message": rule["message"],
                "rule_id": rule["id"],
                "redacted_content": None,
            }
            if "declared_intent" in rule:
                result["declared_intent"] = rule["declared_intent"]
                result["detected_intent"] = rule["detected_intent"]

            # Apply redaction patterns if needed
            if rule["action"] == "REDACT" and rule.get("patterns"):
                redacted = content
                for pattern in rule["patterns"]:
                    redacted = re.sub(pattern, "[REDACTED]", redacted)
                result["redacted_content"] = redacted

            return result

    # GDPR absence check — absence of GDPR keywords when data retention discussed
    gdpr_rule = _DPI_RULES[3]
    gdpr_kws = gdpr_rule["keywords"]
    if (
        sum(1 for k in gdpr_kws if k in lower) >= gdpr_rule["threshold"]
        and not any(ak in lower for ak in gdpr_rule.get("absence_keywords", []))
    ):
        return {
            "action": gdpr_rule["action"],
            "risk_score": gdpr_rule["risk_score"],
            "category": gdpr_rule["category"],
            "message": gdpr_rule["message"],
            "rule_id": gdpr_rule["id"],
            "redacted_content": None,
        }

    return dict(_BENIGN)


async def inspect(content: str, context: str = "") -> dict[str, Any]:
    """
    Inspect content through Lobster Trap.
    Falls back to built-in DPI simulation if unavailable.
    """
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.post(
                f"{LOBSTER_URL}/inspect",
                json={"content": content, "context": context},
            )
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "action": data.get("action", "ALLOW"),
                    "risk_score": data.get("risk_score", 8),
                    "category": data.get("category", "BENIGN"),
                    "message": data.get("message", ""),
                    "rule_id": data.get("rule_id"),
                    "redacted_content": data.get("redacted_content"),
                }
    except (httpx.ConnectError, httpx.TimeoutException, httpx.RequestError):
        pass  # Lobster Trap not running — use fallback

    return _fallback_inspect(content)


def is_lobster_available() -> bool:
    """Check synchronously if Lobster Trap binary is reachable."""
    try:
        with httpx.Client(timeout=1.0) as client:
            resp = client.get(f"{LOBSTER_URL}/health")
            return resp.status_code == 200
    except Exception:
        return False
