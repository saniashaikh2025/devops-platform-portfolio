#!/usr/bin/env python3
"""DevSecOps Pipeline Guard: static security checks for GitHub Actions workflows.

Stdlib-only, text-based analysis (no YAML dependency). It flags common
CI/CD supply-chain mistakes before they reach a runner. It is a guardrail,
not a replacement for CodeQL/Trivy/Gitleaks or a full YAML parser.
"""
import argparse, re, sys
from dataclasses import dataclass

@dataclass
class Finding:
    level: str  # ERROR | WARN
    rule: str
    message: str

SCANNERS = ("codeql", "trivy", "gitleaks", "semgrep", "snyk", "bandit",
            "checkov", "tfsec", "grype", "dependency-review")
LONG_LIVED = ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "GCP_SA_KEY",
              "GOOGLE_APPLICATION_CREDENTIALS_JSON", "AZURE_CLIENT_SECRET")

def check(text: str) -> list[Finding]:
    f, low = [], text.lower()
    # Least-privilege token
    if "write-all" in low:
        f.append(Finding("ERROR", "permissions", "permissions: write-all grants the GITHUB_TOKEN full write access"))
    elif not re.search(r"(?m)^permissions\s*:", text):
        f.append(Finding("WARN", "permissions", "no top-level permissions block; default token permissions may be broader than needed"))
    # Action pinning
    for m in re.finditer(r"uses:\s*([^\s#]+)", text):
        ref = m.group(1)
        if ref.startswith(("./", "docker://")):
            continue
        if "@" not in ref:
            f.append(Finding("ERROR", "pinning", f"action '{ref}' has no ref pinned"))
        elif not re.fullmatch(r"[0-9a-f]{40}", ref.rsplit("@", 1)[1]):
            f.append(Finding("WARN", "pinning", f"action '{ref}' is pinned to a mutable tag/branch, not a full commit SHA"))
    # Dangerous trigger + untrusted checkout
    if "pull_request_target" in low and re.search(r"ref:\s*.*(head\.sha|head\.ref)", text):
        f.append(Finding("ERROR", "pwn-request", "pull_request_target checks out PR head code with secrets available (pwn request)"))
    # Secret leakage / remote code execution
    if re.search(r"echo[^\n]*\$\{\{\s*secrets\.", text):
        f.append(Finding("ERROR", "secrets", "a secret is echoed in a run step; logs/masking are not a control"))
    if re.search(r"(curl|wget)[^\n]*\|\s*(sudo\s+)?(ba)?sh\b", text):
        f.append(Finding("ERROR", "remote-code", "pipe-to-shell downloads and executes unpinned remote code"))
    if re.search(r"run:\s*[^\n]*\$\{\{\s*github\.event\.(issue|pull_request|comment)\.", text):
        f.append(Finding("ERROR", "script-injection", "untrusted event text interpolated directly into a run script; pass via env instead"))
    # Cloud auth: prefer OIDC federation over long-lived keys
    for key in LONG_LIVED:
        if key in text:
            f.append(Finding("WARN", "cloud-auth", f"long-lived credential '{key}' referenced; prefer OIDC federation (role-to-assume / workload identity)"))
    if "id-token: write" in low and "permissions:" not in low:
        f.append(Finding("WARN", "cloud-auth", "id-token: write without an explicit permissions block"))
    # Security scanning present?
    if not any(s in low for s in SCANNERS):
        f.append(Finding("WARN", "scanning", "no SAST/SCA/secret/container scanner step found (e.g. CodeQL, Trivy, Gitleaks)"))
    # Runner hygiene
    if "timeout-minutes" not in low:
        f.append(Finding("WARN", "hygiene", "no timeout-minutes; a hung job can burn runner minutes / hold credentials"))
    if re.search(r"runs-on:\s*self-hosted", text) and "pull_request" in low:
        f.append(Finding("WARN", "runner", "self-hosted runner reachable from pull_request; ensure ephemeral, isolated runners for untrusted code"))
    return f

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workflow", help="path to a GitHub Actions workflow YAML")
    args = p.parse_args(argv)
    text = open(args.workflow, encoding="utf-8").read()
    findings = check(text)
    for x in findings:
        print(f"{x.level:5} [{x.rule}] {x.message}")
    errors = sum(1 for x in findings if x.level == "ERROR")
    warns = len(findings) - errors
    print(f"\n{errors} error(s), {warns} warning(s) in {args.workflow}")
    return 1 if errors else 0

if __name__ == "__main__":
    sys.exit(main())
