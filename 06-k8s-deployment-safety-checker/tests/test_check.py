import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from check import check_deployment, load_manifests

BASE = os.path.join(os.path.dirname(__file__), "..", "examples")

def test_good_deployment_has_no_errors():
    doc = load_manifests(os.path.join(BASE, "good-deployment.yaml"))[0]
    assert [i for i in check_deployment(doc) if i[0] == "error"] == []

def test_bad_deployment_flags_latest_and_missing_resources():
    doc = load_manifests(os.path.join(BASE, "bad-deployment.yaml"))[0]
    messages = " ".join(m for _, m in check_deployment(doc))
    assert "not pinned" in messages
    assert "missing requests.cpu" in messages
    assert "missing livenessProbe" in messages
    assert "runAsNonRoot" in messages
