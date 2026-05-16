"""
Lobster Trap Policy Manager — Load, apply, and update YAML policy rules.
"""

import os
import yaml
from pathlib import Path
from typing import Any

POLICY_PATH = Path(os.getenv("POLICY_PATH", "/app/configs/default_policy.yaml"))


def load_policy() -> dict[str, Any]:
    """Load the current YAML policy from disk."""
    if not POLICY_PATH.exists():
        return {"rules": [], "compliance_mapping": {}}
    with open(POLICY_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def save_policy(policy: dict[str, Any]) -> None:
    """Persist a new/updated policy to disk."""
    POLICY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(POLICY_PATH, "w", encoding="utf-8") as f:
        yaml.dump(policy, f, default_flow_style=False, allow_unicode=True)


def apply_new_rule(rule_yaml: str) -> dict[str, Any]:
    """
    Parse a YAML rule string and append it to the policy file.
    Returns the updated policy.
    """
    try:
        new_rule = yaml.safe_load(rule_yaml)
    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML rule: {e}") from e

    policy = load_policy()
    rules: list[dict] = policy.get("rules", [])

    # Assign a new rule ID if missing
    if "id" not in new_rule:
        existing_ids = [r.get("id", "rule_000") for r in rules]
        max_num = max(
            (int(rid.split("_")[-1]) for rid in existing_ids if rid.startswith("rule_")),
            default=0,
        )
        new_rule["id"] = f"rule_{max_num + 1:03d}"

    # Remove any existing rule with same ID (update semantics)
    rules = [r for r in rules if r.get("id") != new_rule.get("id")]
    rules.append(new_rule)
    policy["rules"] = rules
    save_policy(policy)
    return policy


def get_rule_by_id(rule_id: str) -> dict[str, Any] | None:
    """Find a specific rule by ID."""
    policy = load_policy()
    for rule in policy.get("rules", []):
        if rule.get("id") == rule_id:
            return rule
    return None


def get_compliance_mapping() -> dict[str, Any]:
    """Return the compliance mapping section of the policy."""
    policy = load_policy()
    return policy.get("compliance_mapping", {})
