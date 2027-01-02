# CI/CD Promotion Pipeline with Policy Gates

A reusable multi-environment CI/CD pipeline design — build once, promote the
same immutable image digest through dev → staging → prod — with the promotion
decision made by a small, tested policy engine instead of tribal knowledge.

## Problem

Most pipelines either rebuild the artifact per environment (so staging never
tests what prod runs) or promote on a green build alone, ignoring smoke
results, error budgets, image signing, approvals, and change windows. When a
bad build does reach an environment, "hold" and "roll back" get confused.

## Architecture

```
build ──► test ──► scan/sign ──► deploy dev ──► GATE ──► deploy staging ──► GATE ──► deploy prod
          (pytest)  (Trivy,       (smoke)        │         (smoke+metrics)    │        (approval,
                     Gitleaks,                   │                            │         smoke,
                     Cosign)                     ▼                            ▼         auto-rollback)
                                          promotion_gate.py            promotion_gate.py
                                          promote / hold / rollback    promote / hold / rollback
```

- **One artifact, promoted by digest.** The image is built and signed once;
  every environment deploys the exact digest that passed the previous gate.
- **Evidence-based gates.** Each gate job collects evidence JSON (test
  results, coverage, vulnerability counts, secret scan, image signature,
  smoke results, error rate vs baseline, p95 latency, approvals, change
  window) and `src/promotion_gate.py` returns a decision with reasons.
- **Three decisions, three exit codes** so any CI system can branch on them:
  `promote` (0), `hold` (2 — fix and re-run), `rollback` (3 — the build is
  unhealthy where it already runs, e.g. smoke failures or error budget blown).
- **Per-environment policy.** Staging is deliberately looser (70% coverage,
  up to 5 high vulns, no signature/approval required) than prod (80%
  coverage, zero high/critical vulns, signed image, recorded approval, open
  change window). Skipping an environment (dev → prod) is always held.
- **Two pipeline dialects.** `workflows/github-actions-pipeline.yml` (reusable
  `workflow_call`, environment protection rules, OIDC instead of long-lived
  cloud keys) and `workflows/gitlab-ci.yml` (stages, manual prod job) express
  the same model.

## Usage

```bash
python3 src/promotion_gate.py examples/evidence-promote.json   # PROMOTE, exit 0
python3 src/promotion_gate.py examples/evidence-hold.json      # HOLD, exit 2, reasons listed
python3 src/promotion_gate.py examples/evidence-rollback.json  # ROLLBACK, exit 3
pytest tests/ -q                                               # 5 tests
```

Example hold output:

```
checkout-api 1.4.3: staging -> prod
DECISION: HOLD
  - 1 integration test(s) failing
  - coverage 78% below 80% minimum for prod
  - 2 high vulnerabilities (max 0 for prod)
  - image is not signed; prod requires a signed image
  - prod promotion requires a recorded approval
```

## Design notes

- The gate is a pure function over evidence JSON: no cloud calls, no state.
  That makes policy unit-testable and identical across GitHub Actions,
  GitLab CI, or a local run.
- Rollback is reserved for runtime evidence (smoke failures, error rate over
  budget) — signals the deployed build is actively unhealthy. Static
  findings (vulns, coverage, missing approval) hold promotion without
  touching the running environment.
- Thresholds live in one `POLICY` table keyed by target environment, so
  tightening prod never accidentally tightens staging.

## Honest scope

This is a portfolio project, not production infrastructure. The policy
engine and its tests are real and runnable; the evidence files in
`examples/` are hand-written simulations, and the pipeline YAML references
placeholder `scripts/deploy.sh` / `smoke.sh` / `collect-evidence.sh` steps —
no live cloud deployment happens here. In a real setup those scripts would
call Helm/Argo CD and your metrics stack, and evidence would come from the
actual test/scan/smoke jobs. No employer or client code is included.

## Skills shown

CI/CD design, GitHub Actions reusable workflows, GitLab CI, environment
promotion, deployment gates, image signing (Cosign), vulnerability/secret
scanning, OIDC federation, error budgets, automated rollback, Python.
