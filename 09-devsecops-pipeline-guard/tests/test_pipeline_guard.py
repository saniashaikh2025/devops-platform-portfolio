import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from pipeline_guard import check

ROOT = pathlib.Path(__file__).resolve().parents[1]

def test_good_workflow_is_clean():
    findings = check((ROOT / "examples/good-workflow.yml").read_text())
    assert findings == [], findings

def test_bad_workflow_flags_supply_chain_errors():
    findings = check((ROOT / "examples/bad-workflow.yml").read_text())
    rules = {f.rule for f in findings if f.level == "ERROR"}
    assert {"permissions", "pwn-request", "secrets", "remote-code", "script-injection"} <= rules

def test_mutable_tag_and_missing_scanner_warn():
    findings = check("on: push\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/setup-python@v5\n")
    rules = {f.rule for f in findings}
    assert {"pinning", "scanning", "permissions"} <= rules
