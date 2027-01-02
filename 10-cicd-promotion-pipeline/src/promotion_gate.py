#!/usr/bin/env python3
"""CI/CD promotion gate: decide promote / hold / rollback from deployment evidence.

Reads a JSON evidence document describing one build that has been deployed to
a source environment, and applies promotion policy for moving it to the next
environment (dev -> staging -> prod). Designed to run as a CI step between
stages: exit 0 = promote, exit 2 = hold (needs attention), exit 3 = rollback.

Evidence schema (all fields optional unless noted):
{
  "artifact": {"name": "checkout-api", "version": "1.4.2", "digest": "sha256:..."},
  "source_env": "staging",          # required
  "target_env": "prod",             # required
  "tests": {"unit_passed": 214, "unit_failed": 0, "integration_passed": 38,
            "integration_failed": 0, "coverage_percent": 86},
  "security": {"critical_vulns": 0, "high_vulns": 1, "secrets_found": 0,
               "image_signed": true},
  "smoke": {"checks_passed": 12, "checks_failed": 0},
  "metrics": {"error_rate_percent": 0.2, "p95_latency_ms": 340,
              "baseline_error_rate_percent": 0.3},
  "approval": {"required": true, "approved_by": ["a.reviewer"]},
  "change_window": {"open": true}
}
"""
from __future__ import annotations

import json
import sys

ENV_ORDER = ["dev", "staging", "prod"]

# Per-target-environment policy thresholds.
POLICY = {
    "staging": {
        "min_coverage": 70,
        "max_critical_vulns": 0,
        "max_high_vulns": 5,
        "require_signed_image": False,
        "require_approval": False,
        "max_error_rate_percent": 2.0,
        "max_p95_latency_ms": 1500,
    },
    "prod": {
        "min_coverage": 80,
        "max_critical_vulns": 0,
        "max_high_vulns": 0,
        "require_signed_image": True,
        "require_approval": True,
        "max_error_rate_percent": 1.0,
        "max_p95_latency_ms": 800,
    },
}


def evaluate(evidence: dict) -> dict:
    """Return {decision, reasons[], warnings[]} for the given evidence."""
    reasons: list[str] = []
    warnings: list[str] = []
    rollback = False

    source = evidence.get("source_env")
    target = evidence.get("target_env")
    if source not in ENV_ORDER or target not in ENV_ORDER:
        return {"decision": "hold",
                "reasons": [f"unknown environment: {source!r} -> {target!r}"],
                "warnings": []}
    if ENV_ORDER.index(target) != ENV_ORDER.index(source) + 1:
        return {"decision": "hold",
                "reasons": [f"promotion must be one step: {source} -> {target} is not allowed"],
                "warnings": []}

    policy = POLICY[target]
    tests = evidence.get("tests", {})
    security = evidence.get("security", {})
    smoke = evidence.get("smoke", {})
    metrics = evidence.get("metrics", {})
    approval = evidence.get("approval", {})

    # --- Build quality gates (hold) ---
    if tests.get("unit_failed", 0) > 0:
        reasons.append(f"{tests['unit_failed']} unit test(s) failing")
    if tests.get("integration_failed", 0) > 0:
        reasons.append(f"{tests['integration_failed']} integration test(s) failing")
    coverage = tests.get("coverage_percent")
    if coverage is None:
        warnings.append("no coverage reported")
    elif coverage < policy["min_coverage"]:
        reasons.append(f"coverage {coverage}% below {policy['min_coverage']}% minimum for {target}")

    # --- Security gates (hold) ---
    if security.get("secrets_found", 0) > 0:
        reasons.append(f"{security['secrets_found']} secret(s) detected in artifact")
    if security.get("critical_vulns", 0) > policy["max_critical_vulns"]:
        reasons.append(f"{security['critical_vulns']} critical vulnerabilities "
                       f"(max {policy['max_critical_vulns']} for {target})")
    if security.get("high_vulns", 0) > policy["max_high_vulns"]:
        reasons.append(f"{security['high_vulns']} high vulnerabilities "
                       f"(max {policy['max_high_vulns']} for {target})")
    if policy["require_signed_image"] and not security.get("image_signed"):
        reasons.append(f"image is not signed; {target} requires a signed image")

    # --- Runtime evidence from the source environment ---
    # Smoke failures after deploy mean the build is unhealthy where it already
    # runs: roll back there instead of merely holding promotion.
    if smoke.get("checks_failed", 0) > 0:
        rollback = True
        reasons.append(f"{smoke['checks_failed']} smoke check(s) failing in {source}; "
                       f"roll back {source} before any promotion")

    error_rate = metrics.get("error_rate_percent")
    baseline = metrics.get("baseline_error_rate_percent")
    if error_rate is not None:
        if error_rate > policy["max_error_rate_percent"]:
            rollback = True
            reasons.append(f"error rate {error_rate}% in {source} exceeds "
                           f"{policy['max_error_rate_percent']}% budget; roll back")
        elif baseline is not None and error_rate > max(baseline * 2, baseline + 0.5):
            warnings.append(f"error rate {error_rate}% is well above baseline {baseline}%")
    p95 = metrics.get("p95_latency_ms")
    if p95 is not None and p95 > policy["max_p95_latency_ms"]:
        reasons.append(f"p95 latency {p95}ms exceeds {policy['max_p95_latency_ms']}ms budget for {target}")

    # --- Process gates (hold) ---
    if policy["require_approval"] and not approval.get("approved_by"):
        reasons.append(f"{target} promotion requires a recorded approval")
    window = evidence.get("change_window", {})
    if target == "prod" and window.get("open") is False:
        reasons.append("change window is closed for prod")

    if rollback:
        decision = "rollback"
    elif reasons:
        decision = "hold"
    else:
        decision = "promote"
    return {"decision": decision, "reasons": reasons, "warnings": warnings}


EXIT_CODES = {"promote": 0, "hold": 2, "rollback": 3}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: promotion_gate.py <evidence.json>", file=sys.stderr)
        return 64
    with open(argv[1], encoding="utf-8") as fh:
        evidence = json.load(fh)
    result = evaluate(evidence)
    artifact = evidence.get("artifact", {})
    label = f"{artifact.get('name', 'artifact')} {artifact.get('version', '')}".strip()
    print(f"{label}: {evidence.get('source_env')} -> {evidence.get('target_env')}")
    print(f"DECISION: {result['decision'].upper()}")
    for reason in result["reasons"]:
        print(f"  - {reason}")
    for warning in result["warnings"]:
        print(f"  ! {warning}")
    return EXIT_CODES[result["decision"]]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
