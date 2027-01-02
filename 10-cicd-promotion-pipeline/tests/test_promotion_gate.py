import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from promotion_gate import evaluate  # noqa: E402

GOOD_PROD = {
    "artifact": {"name": "checkout-api", "version": "1.4.2"},
    "source_env": "staging",
    "target_env": "prod",
    "tests": {"unit_failed": 0, "integration_failed": 0, "coverage_percent": 86},
    "security": {"critical_vulns": 0, "high_vulns": 0, "secrets_found": 0,
                 "image_signed": True},
    "smoke": {"checks_passed": 12, "checks_failed": 0},
    "metrics": {"error_rate_percent": 0.2, "p95_latency_ms": 340,
                "baseline_error_rate_percent": 0.3},
    "approval": {"approved_by": ["a.reviewer"]},
    "change_window": {"open": True},
}


def test_healthy_build_promotes_to_prod():
    result = evaluate(copy.deepcopy(GOOD_PROD))
    assert result["decision"] == "promote", result


def test_missing_approval_and_unsigned_image_holds():
    evidence = copy.deepcopy(GOOD_PROD)
    evidence["approval"] = {}
    evidence["security"]["image_signed"] = False
    result = evaluate(evidence)
    assert result["decision"] == "hold"
    assert any("approval" in r for r in result["reasons"])
    assert any("signed" in r for r in result["reasons"])


def test_smoke_failure_triggers_rollback_not_hold():
    evidence = copy.deepcopy(GOOD_PROD)
    evidence["smoke"]["checks_failed"] = 2
    result = evaluate(evidence)
    assert result["decision"] == "rollback"


def test_skipping_environment_is_held():
    evidence = copy.deepcopy(GOOD_PROD)
    evidence["source_env"] = "dev"
    result = evaluate(evidence)
    assert result["decision"] == "hold"
    assert any("one step" in r for r in result["reasons"])


def test_staging_policy_is_looser_than_prod():
    evidence = copy.deepcopy(GOOD_PROD)
    evidence["source_env"], evidence["target_env"] = "dev", "staging"
    evidence["tests"]["coverage_percent"] = 74
    evidence["security"].update({"high_vulns": 3, "image_signed": False})
    evidence["approval"] = {}
    assert evaluate(evidence)["decision"] == "promote"
    # The same evidence aimed at prod must hold.
    evidence["source_env"], evidence["target_env"] = "staging", "prod"
    assert evaluate(evidence)["decision"] == "hold"
