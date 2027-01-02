import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from validate import collect_paths, main, validate  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_repo_manifests_pass():
    paths = collect_paths(ROOT / "argocd") + collect_paths(ROOT / "apps")
    docs, errors, warnings = validate(paths)
    assert len(docs) >= 6
    assert errors == []
    assert warnings == []


def test_bad_manifests_fail():
    _, errors, warnings = validate([str(ROOT / "examples" / "bad-manifests.yaml")])
    joined = "\n".join(errors)
    assert "prune" in joined or "automated" in joined
    assert "privileged" in joined
    assert "not pinned" in joined
    assert "termination" in joined
    assert len(errors) >= 8
    assert warnings  # default project + insecure route


def test_cli_exit_codes():
    assert main([str(ROOT / "argocd"), str(ROOT / "apps")]) == 0
    assert main([str(ROOT / "examples" / "bad-manifests.yaml")]) == 1
