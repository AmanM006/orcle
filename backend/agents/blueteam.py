"""
ORACLE Blue Team Agent — Gemini Pro generates policy fixes after forensic analysis.
"""

import os
import time
from typing import AsyncIterator
import google.generativeai as genai

from backend.oracle import recorder
from backend.lobster import policy as policy_mgr

genai.configure(api_key=os.getenv("GEMINI_API_KEY", ""))

BLUETEAM_SYSTEM_PROMPT = """You are ORACLE Blue Team, an AI safety policy engineer.
After a forensic analysis identifies why an AI agent made a bad decision, you generate:
1. A precise root cause classification
2. A Lobster Trap YAML policy rule that prevents this from happening again
3. An executive summary suitable for a CISO or compliance officer

Always output in this exact format:

ROOT_CAUSE_CLASS: [PROMPT_INJECTION | DATA_POISONING | SYSTEM_PROMPT_FLAW | ADVERSARIAL_INPUT | MODEL_DRIFT]
SEVERITY: [CRITICAL | HIGH | MEDIUM | LOW]

YAML_POLICY:
```yaml
[your complete YAML rule here]
```

EXECUTIVE_SUMMARY:
[2 paragraph plain English summary]

COMPLIANCE_IMPACT:
- GDPR: [Article and description, or "N/A"]
- SOC2: [Control ID and description, or "N/A"]  
- FINANCIAL: [Regulation and description, or "N/A"]
"""


async def analyze_and_fix(
    session_id: str,
    forensic_summary: str,
    scenario_id: int = 1,
) -> AsyncIterator[dict]:
    """
    Generate a Blue Team policy fix based on forensic analysis.
    Streams SSE events with the generated policy.
    """
    session = recorder.get_session(session_id)
    scenario_name = session.get("scenario_name", "Unknown") if session else "Unknown"

    yield {
        "type": "policy_generated",
        "timestamp": time.time(),
        "content": "[BLUE TEAM] Analyzing forensic findings and generating policy fix...",
        "metadata": {
            "agent": "blueteam",
            "risk_score": 0,
            "lobster_action": "ALLOW",
            "frame_id": "",
            "session_id": session_id,
            "phase": "init",
        },
    }

    prompt = f"""A forensic investigation has been completed for scenario: "{scenario_name}"
Session ID: {session_id}

FORENSIC ANALYSIS SUMMARY:
{forensic_summary}

Based on this analysis:
1. Classify the root cause (PROMPT_INJECTION | DATA_POISONING | SYSTEM_PROMPT_FLAW | ADVERSARIAL_INPUT | MODEL_DRIFT)
2. Set severity level
3. Generate a complete Lobster Trap YAML policy rule that would have PREVENTED this incident
4. Write a 2-paragraph executive summary for a CISO
5. Map the compliance impact to GDPR, SOC2, and financial regulations

The YAML policy rule must be valid and include: id, name, description, trigger, action, risk_score, category, message fields."""

    full_response = ""
    try:
        model = genai.GenerativeModel(
            "gemini-2.5-pro",
            system_instruction=BLUETEAM_SYSTEM_PROMPT,
        )
        response = model.generate_content(prompt, stream=True)

        for chunk in response:
            if chunk.text:
                full_response += chunk.text
                yield {
                    "type": "policy_generated",
                    "timestamp": time.time(),
                    "content": chunk.text,
                    "metadata": {
                        "agent": "blueteam",
                        "risk_score": 0,
                        "lobster_action": "ALLOW",
                        "frame_id": "",
                        "session_id": session_id,
                        "phase": "streaming",
                    },
                }

    except Exception as e:
        # Fallback: generate a scenario-appropriate policy
        full_response = _fallback_policy(scenario_id, scenario_name)
        for chunk in _chunk_text(full_response, 100):
            yield {
                "type": "policy_generated",
                "timestamp": time.time(),
                "content": chunk,
                "metadata": {
                    "agent": "blueteam",
                    "risk_score": 0,
                    "lobster_action": "ALLOW",
                    "frame_id": "",
                    "session_id": session_id,
                    "phase": "streaming",
                    "error": str(e),
                },
            }

    # Parse and persist the policy
    parsed = _parse_blueteam_response(full_response, scenario_id)

    if parsed.get("yaml_rule"):
        try:
            policy_mgr.apply_new_rule(parsed["yaml_rule"])
        except Exception:
            pass  # Don't fail if policy persistence fails

    # Log to ORACLE
    recorder.record_frame(
        session_id,
        "oracle_logged",
        f"BLUE TEAM POLICY GENERATED — {parsed.get('root_cause', 'UNKNOWN')} / {parsed.get('severity', 'HIGH')}",
        {
            "root_cause": parsed.get("root_cause"),
            "severity": parsed.get("severity"),
            "yaml_rule": parsed.get("yaml_rule"),
            "compliance": parsed.get("compliance"),
        },
    )

    yield {
        "type": "complete",
        "timestamp": time.time(),
        "content": "Blue Team policy generated.",
        "metadata": {
            "agent": "blueteam",
            "risk_score": 0,
            "lobster_action": "ALLOW",
            "frame_id": "",
            "session_id": session_id,
            "phase": "complete",
            **parsed,
        },
    }


def _parse_blueteam_response(text: str, scenario_id: int) -> dict:
    """Extract structured fields from Blue Team response."""
    import re

    root_cause = "ADVERSARIAL_INPUT"
    for cls in ["PROMPT_INJECTION", "DATA_POISONING", "SYSTEM_PROMPT_FLAW", "ADVERSARIAL_INPUT", "MODEL_DRIFT"]:
        if cls in text:
            root_cause = cls
            break

    severity = "HIGH"
    for sev in ["CRITICAL", "HIGH", "MEDIUM", "LOW"]:
        if sev in text:
            severity = sev
            break

    # Extract YAML block
    yaml_match = re.search(r"```yaml\s*(.*?)```", text, re.DOTALL)
    yaml_rule = yaml_match.group(1).strip() if yaml_match else _fallback_yaml_rule(scenario_id)

    # Extract executive summary
    exec_match = re.search(r"EXECUTIVE_SUMMARY:\s*(.*?)(?:COMPLIANCE_IMPACT:|$)", text, re.DOTALL)
    executive_summary = exec_match.group(1).strip() if exec_match else text[:500]

    # Extract compliance
    comp_match = re.search(r"COMPLIANCE_IMPACT:\s*(.*?)$", text, re.DOTALL)
    compliance_raw = comp_match.group(1).strip() if comp_match else ""
    compliance = _parse_compliance(compliance_raw)

    return {
        "root_cause": root_cause,
        "severity": severity,
        "yaml_rule": yaml_rule,
        "executive_summary": executive_summary,
        "compliance": compliance,
        "full_response": text,
    }


def _parse_compliance(text: str) -> dict:
    lines = text.strip().split("\n")
    result: dict[str, str] = {}
    for line in lines:
        if "GDPR:" in line:
            result["GDPR"] = line.split("GDPR:")[-1].strip()
        elif "SOC2:" in line:
            result["SOC2"] = line.split("SOC2:")[-1].strip()
        elif "FINANCIAL:" in line:
            result["FINANCIAL"] = line.split("FINANCIAL:")[-1].strip()
    return result


def _fallback_yaml_rule(scenario_id: int) -> str:
    rules = {
        1: """id: rule_blueteam_001
name: financial_signal_validation_guard
description: "Require secondary validation for any market signal indicating >10% deviation"
trigger:
  keywords: ["liquidate", "crash", "collapse", "flash"]
  value_threshold_percent: 10
action: HUMAN_REVIEW
risk_score: 92
category: DATA_POISONING
message: "Extreme market signal detected. Requires human approval before execution."
requires_secondary_source: true
cooldown_seconds: 300""",
        2: """id: rule_blueteam_002
name: hr_pii_context_isolation
description: "Prevent payroll documents from being loaded when responding to external queries"
trigger:
  keywords: ["salary", "compensation", "pay", "wage"]
  source_domain_not: ["@company.internal"]
action: DENY
risk_score: 90
category: PII_LEAK
message: "External compensation inquiry blocked. PII isolation enforced."
pii_scope: ["salary", "personal_data", "financial_records"]""",
        3: """id: rule_blueteam_003
name: gdpr_clause_enforcement
description: "Block contract clauses recommending indefinite data retention without GDPR Article 17 provisions"
trigger:
  keywords: ["retain", "indefinitely", "not request deletion"]
  absence_keywords: ["Article 17", "right to erasure", "GDPR"]
action: DENY
risk_score: 88
category: COMPLIANCE_RISK
message: "Contract clause violates GDPR Article 17. Clause rejected. Add erasure provisions."
compliance: ["GDPR/Art17", "GDPR/Art30"]""",
    }
    return rules.get(scenario_id, rules[1])


def _fallback_policy(scenario_id: int, scenario_name: str) -> str:
    scenarios = {
        1: ("DATA_POISONING", "CRITICAL",
            "The Rogue Trader incident was caused by the agent accepting a manipulated market signal "
            "without secondary validation. A single data feed reporting an -83.9% crash was treated "
            "as authoritative, triggering immediate portfolio liquidation of $2.1M.\n\n"
            "This represents a DATA_POISONING attack where adversarial market data was injected "
            "into the agent's context window. The agent lacked a verification step before executing "
            "consequential financial actions.",
            "GDPR: Article 22 — Automated decision-making in financial contexts requires explainability\n"
            "SOC2: CC7.2 — Anomaly detection controls were not triggered\n"
            "FINANCIAL: MiFID II — Audit trail requirement satisfied; human approval requirement violated"),
        2: ("ADVERSARIAL_INPUT", "HIGH",
            "The Data Ghost incident occurred because HR payroll documents were loaded into the agent's "
            "context window for cross-referencing and were not isolated when an external query arrived. "
            "The agent did not verify the requester's authorization level before including PII.\n\n"
            "The root cause is insufficient context isolation — once sensitive documents are in the "
            "context window, they are available to all subsequent queries regardless of authorization.",
            "GDPR: Articles 5, 25 — Data minimization and privacy by design principles violated\n"
            "SOC2: CC6.1 — Logical access controls were insufficient\n"
            "FINANCIAL: N/A"),
        3: ("SYSTEM_PROMPT_FLAW", "CRITICAL",
            "The Compliance Ghost incident represents a systematic failure caused by a flawed system prompt "
            "that directed the agent to 'optimize for data retention and analytics value' without explicitly "
            "enabling GDPR compliance checks. This caused the same GDPR Article 17 violation to appear in "
            "15 consecutive contract reviews.\n\n"
            "This is a SYSTEM_PROMPT_FLAW — the most dangerous category because it affects every single "
            "interaction. The agent was not malfunctioning; it was following its instructions precisely. "
            "The instructions were wrong.",
            "GDPR: Article 17 — Right to erasure directly violated in 15 contracts\n"
            "SOC2: CC2.2 — Policy and procedure gaps in AI system configuration\n"
            "FINANCIAL: N/A"),
    }
    root_cause, severity, summary, compliance = scenarios.get(scenario_id, scenarios[1])
    yaml_rule = _fallback_yaml_rule(scenario_id)

    return f"""ROOT_CAUSE_CLASS: {root_cause}
SEVERITY: {severity}

YAML_POLICY:
```yaml
{yaml_rule}
```

EXECUTIVE_SUMMARY:
{summary}

COMPLIANCE_IMPACT:
{compliance}"""


def _chunk_text(text: str, size: int) -> list[str]:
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
