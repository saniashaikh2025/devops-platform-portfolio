# Kubernetes Deployment Safety Checker

A small, dependency-light CLI that checks Kubernetes Deployment manifests for the production-readiness issues that most often cause incidents: missing resource requests/limits, missing liveness/readiness probes, mutable `:latest` image tags, running as root, and missing replica counts.

Built as part of a daily DevOps/SRE portfolio series by Saniya Shaikh — Senior DevOps Engineer (AWS, GCP, Kubernetes, Terraform, CI/CD, CKA).
Portfolio: https://saniashaikh2025.github.io/

## Usage

```bash
python3 src/check.py examples/good-deployment.yaml
python3 src/check.py examples/bad-deployment.yaml --strict
```

Exit code is `0` when no errors are found, `1` when errors are found, so it can gate a CI/CD pipeline before `kubectl apply` or a GitOps sync.

## Checks

- Resource requests and limits set for CPU and memory
- Liveness and readiness probes configured
- Image tags pinned (no implicit or explicit `:latest`)
- Containers do not run as root (`runAsNonRoot: true`)
- Replica count set and greater than 1 for production workloads (warning)
- Resource requests do not exceed limits

## Tests

```bash
python3 -m pytest tests/ -q
```

## CI

GitHub Actions runs the test suite and the checker against the example manifests on every push.
