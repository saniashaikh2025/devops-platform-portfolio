# DevSecOps Pipeline Guard

A small, dependency-free static checker for GitHub Actions workflows that flags
common CI/CD supply-chain mistakes **before** they reach a runner — the class of
issues behind real pipeline compromises, and a recurring theme in Gulf
DevSecOps / platform roles (secure CI/CD on GCP/AWS, OpenShift DevSecOps).

By Saniya Shaikh — Senior DevOps / Platform Engineer (8+ years, AWS, GCP,
Kubernetes, Terraform, CI/CD, CKA). Portfolio: https://saniashaikh2025.github.io/

## Problem

Pipelines are production access in disguise. A workflow with `write-all`
permissions, mutable action tags, long-lived cloud keys, or a
`pull_request_target` checkout of fork code can leak secrets or ship tampered
artefacts — and none of that shows up in application code review.

## What it checks

| Rule | Level | Why it matters |
|---|---|---|
| `permissions: write-all` / missing permissions block | ERROR / WARN | Least-privilege `GITHUB_TOKEN` |
| Actions not pinned to a full commit SHA | WARN (ERROR if no ref) | Mutable tags can be repointed (supply-chain) |
| `pull_request_target` + PR-head checkout | ERROR | "Pwn request": untrusted code with secrets |
| Secret echoed in `run:` | ERROR | Log masking is not a control |
| `curl … \| bash` | ERROR | Unpinned remote code execution |
| Event text interpolated into `run:` | ERROR | Script injection; pass via `env:` instead |
| Long-lived cloud keys (`AWS_SECRET_ACCESS_KEY`, …) | WARN | Prefer OIDC federation / workload identity |
| No scanner step (CodeQL, Trivy, Gitleaks, …) | WARN | SAST/SCA/secret scanning belongs in CI |
| No `timeout-minutes`; self-hosted + `pull_request` | WARN | Runner hygiene / isolation |

## Usage

```bash
python3 src/pipeline_guard.py examples/good-workflow.yml   # 0 errors, exit 0
python3 src/pipeline_guard.py examples/bad-workflow.yml    # errors listed, exit 1
python3 -m pytest -q                                       # 3 tests
```

Exit code is non-zero when any ERROR is found, so it drops straight into CI as
a gate (see `.github/workflows/ci.yml`, which also guards its own example).

## Design notes / honest scope

- **Real:** the checker, rules, examples, tests and CI workflow in this folder.
  It runs anywhere with Python 3.10+, no installs, no cloud account, no secrets.
- **Simulated / illustrative:** the example workflows. The AWS account ID and
  two of the pinned SHAs in `good-workflow.yml` are placeholders (labelled
  "pinned example SHA") — replace with real, verified SHAs before use. No
  employer/client code, no invented metrics.
- **Limits:** text-based analysis, not a full YAML parser — it will not catch
  every obfuscation, and it complements rather than replaces CodeQL, Trivy,
  Gitleaks and branch protection. Treat warnings as review prompts.

## Skills shown

DevSecOps, CI/CD security (GitHub Actions), supply-chain hardening, OIDC cloud
federation (AWS/GCP), least-privilege IAM thinking, Python, automated testing.
