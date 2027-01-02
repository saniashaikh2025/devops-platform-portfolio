import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from plan_risk import check_plan, main  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name):
    return json.loads((ROOT / "examples" / name).read_text())


def test_good_plan_is_clean():
    report = check_plan(load("good-plan.json"))
    assert report.errors == 0 and report.warnings == 0


def test_bad_plan_flags_every_risk():
    report = check_plan(load("bad-plan.json"))
    rules = {f.rule for f in report.findings}
    assert {"destructive-delete", "public-ingress", "public-bucket",
            "iam-admin-wildcard", "replacement"} <= rules
    assert report.errors == 4 and report.warnings == 1


def test_cli_exit_codes(capsys):
    assert main([str(ROOT / "examples" / "good-plan.json")]) == 0
    assert main([str(ROOT / "examples" / "bad-plan.json")]) == 1
    assert main([str(ROOT / "examples" / "bad-plan.json"), "--fail-on", "never"]) == 0
    assert "error(s)" in capsys.readouterr().out
