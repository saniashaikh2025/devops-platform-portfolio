#!/usr/bin/env python3
"""Check Kubernetes Deployment manifests for production-readiness issues."""
import argparse, sys

try:
    import yaml
except ImportError:
    yaml = None

def load_manifests(path):
    text = open(path).read()
    if yaml is not None:
        return [d for d in yaml.safe_load_all(text) if d]
    raise SystemExit("PyYAML is required: pip install pyyaml")

def check_deployment(doc):
    issues = []  # (severity, message)
    name = doc.get("metadata", {}).get("name", "<unnamed>")
    spec = doc.get("spec", {})
    replicas = spec.get("replicas")
    if replicas is None:
        issues.append(("warning", f"{name}: replicas not set (defaults to 1)"))
    elif replicas < 2:
        issues.append(("warning", f"{name}: replicas={replicas}, single point of failure"))
    pod_spec = spec.get("template", {}).get("spec", {})
    for c in pod_spec.get("containers", []):
        cname = c.get("name", "<unnamed>")
        image = c.get("image", "")
        tag = image.rsplit(":", 1)[-1] if ":" in image.rsplit("/", 1)[-1] else None
        if tag is None or tag == "latest":
            issues.append(("error", f"{name}/{cname}: image '{image}' is not pinned to a version tag"))
        resources = c.get("resources", {})
        requests, limits = resources.get("requests", {}), resources.get("limits", {})
        for kind, values in (("requests", requests), ("limits", limits)):
            for res in ("cpu", "memory"):
                if res not in values:
                    issues.append(("error", f"{name}/{cname}: missing {kind}.{res}"))
        for probe in ("livenessProbe", "readinessProbe"):
            if probe not in c:
                issues.append(("error", f"{name}/{cname}: missing {probe}"))
        sc = c.get("securityContext", {})
        if sc.get("runAsNonRoot") is not True:
            issues.append(("error", f"{name}/{cname}: securityContext.runAsNonRoot is not true"))
        if sc.get("allowPrivilegeEscalation") is not False:
            issues.append(("warning", f"{name}/{cname}: allowPrivilegeEscalation should be false"))
    return issues

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--strict", action="store_true", help="treat warnings as failures")
    args = ap.parse_args(argv)
    errors = warnings = 0
    for path in args.files:
        for doc in load_manifests(path):
            if doc.get("kind") != "Deployment":
                continue
            for severity, msg in check_deployment(doc):
                print(f"{severity.upper()}: {msg}")
                errors += severity == "error"
                warnings += severity == "warning"
    print(f"\n{errors} error(s), {warnings} warning(s)")
    return 1 if errors or (args.strict and warnings) else 0

if __name__ == "__main__":
    sys.exit(main())
