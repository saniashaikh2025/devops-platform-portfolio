#!/usr/bin/env python3
"""Validate Argo CD + OpenShift-aware manifests before a GitOps sync.

Checks the things that most often break a first OpenShift GitOps rollout:
- Argo CD Application / ApplicationSet automated sync (prune + selfHeal)
- SCC restricted-v2 compatible securityContext (non-root, no privilege
  escalation, drop ALL capabilities, RuntimeDefault seccomp)
- OpenShift Route with TLS termination pointing at a Service
- Pinned images, resource requests/limits, and probes

This is a static, offline checker. It does not talk to a cluster and does
not prove a manifest will be admitted by a real OpenShift SCC / Argo CD
instance -- it catches the common, reviewable mistakes in Git first.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

import yaml


def load_documents(paths):
    docs = []
    for path in paths:
        text = pathlib.Path(path).read_text(encoding="utf-8")
        for doc in yaml.safe_load_all(text):
            if isinstance(doc, dict) and doc.get("kind"):
                docs.append((str(path), doc))
    return docs


def collect_paths(target):
    p = pathlib.Path(target)
    if p.is_dir():
        return sorted(
            str(x) for x in p.rglob("*") if x.suffix in {".yaml", ".yml"}
        )
    return [str(p)]


def check_sync_policy(owner, sync, errors):
    automated = (sync or {}).get("automated")
    if not automated:
        errors.append(f"{owner}: syncPolicy.automated is missing (manual sync only)")
        return
    if automated.get("prune") is not True:
        errors.append(f"{owner}: syncPolicy.automated.prune should be true")
    if automated.get("selfHeal") is not True:
        errors.append(f"{owner}: syncPolicy.automated.selfHeal should be true")


def check_application(path, doc, errors, warnings):
    name = doc.get("metadata", {}).get("name", "?")
    owner = f"Application/{name}"
    spec = doc.get("spec", {})
    if spec.get("project") in (None, "default"):
        warnings.append(f"{owner}: uses the 'default' Argo CD project; prefer a scoped AppProject")
    dest = spec.get("destination", {})
    if not dest.get("namespace"):
        errors.append(f"{owner}: spec.destination.namespace is missing")
    if not (spec.get("source") or spec.get("sources")):
        errors.append(f"{owner}: spec.source is missing")
    check_sync_policy(owner, spec.get("syncPolicy"), errors)


def check_applicationset(path, doc, errors, warnings):
    name = doc.get("metadata", {}).get("name", "?")
    owner = f"ApplicationSet/{name}"
    spec = doc.get("spec", {})
    if not spec.get("generators"):
        errors.append(f"{owner}: spec.generators is missing")
    template_spec = spec.get("template", {}).get("spec", {})
    if not template_spec:
        errors.append(f"{owner}: spec.template.spec is missing")
        return
    check_sync_policy(owner + " template", template_spec.get("syncPolicy"), errors)


def check_container(owner, container, errors):
    image = container.get("image", "")
    if not image or image.endswith(":latest") or ":" not in image.rsplit("/", 1)[-1]:
        errors.append(f"{owner}: image '{image}' is not pinned to a specific tag")
    sc = container.get("securityContext") or {}
    if sc.get("privileged") is True:
        errors.append(f"{owner}: privileged containers are rejected by restricted SCCs")
    if sc.get("allowPrivilegeEscalation") is not False:
        errors.append(f"{owner}: allowPrivilegeEscalation must be false (restricted-v2 SCC)")
    if sc.get("runAsUser") == 0:
        errors.append(f"{owner}: runAsUser 0 (root) is rejected by restricted SCCs")
    drops = (sc.get("capabilities") or {}).get("drop") or []
    if "ALL" not in drops:
        errors.append(f"{owner}: capabilities.drop must include ALL (restricted-v2 SCC)")
    resources = container.get("resources") or {}
    for section in ("requests", "limits"):
        values = resources.get(section) or {}
        for key in ("cpu", "memory"):
            if key not in values:
                errors.append(f"{owner}: resources.{section}.{key} is missing")
    for probe in ("livenessProbe", "readinessProbe"):
        if probe not in container:
            errors.append(f"{owner}: {probe} is missing")


def check_deployment(path, doc, errors, warnings):
    name = doc.get("metadata", {}).get("name", "?")
    pod_spec = doc.get("spec", {}).get("template", {}).get("spec", {})
    pod_sc = pod_spec.get("securityContext") or {}
    if pod_sc.get("runAsNonRoot") is not True:
        errors.append(f"Deployment/{name}: pod securityContext.runAsNonRoot must be true")
    seccomp = (pod_sc.get("seccompProfile") or {}).get("type")
    if seccomp != "RuntimeDefault":
        warnings.append(
            f"Deployment/{name}: seccompProfile.type should be RuntimeDefault for restricted-v2"
        )
    containers = pod_spec.get("containers") or []
    if not containers:
        errors.append(f"Deployment/{name}: no containers defined")
    for container in containers:
        check_container(f"Deployment/{name}/{container.get('name', '?')}", container, errors)


def check_route(path, doc, errors, warnings):
    name = doc.get("metadata", {}).get("name", "?")
    spec = doc.get("spec", {})
    tls = spec.get("tls") or {}
    if tls.get("termination") not in ("edge", "reencrypt", "passthrough"):
        errors.append(f"Route/{name}: spec.tls.termination must be edge, reencrypt or passthrough")
    if tls.get("insecureEdgeTerminationPolicy") == "Allow":
        warnings.append(f"Route/{name}: insecure HTTP is allowed; prefer Redirect")
    target = spec.get("to") or {}
    if target.get("kind") != "Service" or not target.get("name"):
        errors.append(f"Route/{name}: spec.to must reference a Service by name")


CHECKS = {
    "Application": check_application,
    "ApplicationSet": check_applicationset,
    "Deployment": check_deployment,
    "Route": check_route,
}


def validate(paths):
    errors, warnings = [], []
    docs = load_documents(paths)
    if not docs:
        errors.append("no Kubernetes documents found")
    for path, doc in docs:
        check = CHECKS.get(doc["kind"])
        if check:
            check(path, doc, errors, warnings)
    return docs, errors, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("targets", nargs="+", help="YAML files or directories")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    args = parser.parse_args(argv)

    paths = [p for target in args.targets for p in collect_paths(target)]
    docs, errors, warnings = validate(paths)
    for warning in warnings:
        print(f"WARN  {warning}")
    for error in errors:
        print(f"ERROR {error}")
    print(f"checked {len(docs)} documents in {len(paths)} files: "
          f"{len(errors)} errors, {len(warnings)} warnings")
    if errors or (args.strict and warnings):
        return 1
    print("OK: manifests are GitOps- and restricted-SCC-ready (static check only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
