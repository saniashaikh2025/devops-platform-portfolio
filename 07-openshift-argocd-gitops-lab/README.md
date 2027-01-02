# OpenShift + Argo CD GitOps Lab

An app-of-apps / ApplicationSet GitOps layout with OpenShift-aware
manifests (Route with edge TLS, restricted-v2 SCC-compatible
`securityContext`), plus a small offline validator that fails CI before
Argo CD ever syncs a broken or insecure manifest.

Built as part of a daily DevOps/platform portfolio series by Saniya Shaikh
— Senior DevOps / Platform Engineer (AWS, GCP, Kubernetes, Terraform,
CI/CD, CKA), 8+ years.
Portfolio: https://saniashaikh2025.github.io/ ·
GitHub: https://github.com/saniashaikh2025

## Problem
Most first OpenShift GitOps rollouts fail on the same reviewable issues:
Applications without automated prune/self-heal, pods that vanilla
Kubernetes accepts but OpenShift's restricted SCC rejects (root,
privileged, extra capabilities), Routes serving plain HTTP, and
unpinned `:latest` images. This lab encodes those checks in Git/CI so
they are caught in a pull request, not at admission or sync time.

## Architecture
```
argocd/
  app-of-apps.yaml        root Application -> syncs argocd/apps/
  apps/demo-api.yaml      child Application -> apps/demo-api/base
  applicationset.yaml     list generator: dev / stage / prod Applications
apps/demo-api/base/       Kustomize base: Deployment + Service + Route
src/validate.py           offline manifest validator (no cluster needed)
docs/openshift-notes.md   Routes, SCCs, Operators/OLM — design notes
examples/bad-manifests.yaml  intentionally broken; validator must reject it
```

## Honest scope: simulated vs real
- **Real:** the manifests, the ApplicationSet/app-of-apps structure, the
  validator, its tests, and the CI workflow. All of it runs offline.
- **Simulated:** no live OpenShift cluster was used and nothing was
  applied or synced. This does not claim production OpenShift
  experience; it demonstrates the standard patterns (restricted-v2 SCC,
  edge-terminated Routes, OpenShift GitOps namespace conventions) in a
  form ready to apply on OpenShift Local or a sandbox cluster.
- No employer/client code, no secrets, no paid cloud resources.

## Usage
```bash
pip install -r requirements.txt
python3 src/validate.py argocd apps --strict     # expect: 0 errors
python3 src/validate.py examples/bad-manifests.yaml  # expect: exit 1
python3 -m pytest tests/ -q
```
Exit code is `0` when no errors are found and `1` otherwise, so the
validator can gate a pipeline before an Argo CD sync.

On a real cluster with OpenShift GitOps installed, the entry point is:
```bash
oc apply -f argocd/app-of-apps.yaml   # then Argo CD reconciles the rest
```

## What the validator checks
- Argo CD Application/ApplicationSet: `automated` sync with
  `prune: true` and `selfHeal: true`, destination namespace set,
  warning on the unscoped `default` AppProject
- Deployment (restricted-v2 SCC): `runAsNonRoot`, no privileged
  containers, `allowPrivilegeEscalation: false`, drop `ALL`
  capabilities, `RuntimeDefault` seccomp, pinned image tag,
  CPU/memory requests+limits, liveness/readiness probes
- Route: TLS termination set (edge/reencrypt/passthrough), points at a
  Service, warning if insecure HTTP is allowed

## Design notes
See [docs/openshift-notes.md](docs/openshift-notes.md) for Routes vs
Ingress, SCC details, the Operators/OLM boundary (cluster team installs
operators; platform team owns GitOps apps), and why app-of-apps +
ApplicationSet were chosen.

## Skills shown
Kubernetes · OpenShift (Routes, SCCs, Operators/OLM concepts) · Argo CD
(app-of-apps, ApplicationSet, automated sync) · GitOps · Kustomize ·
Python · GitHub Actions CI · DevSecOps shift-left validation
