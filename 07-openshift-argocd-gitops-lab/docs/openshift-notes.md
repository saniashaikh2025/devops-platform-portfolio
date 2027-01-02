# OpenShift notes: Routes, SCCs, Operators / OLM

Honest scope: this lab is **static and simulated**. The manifests and the
validator are real and tested offline; nothing here was applied to a live
OpenShift cluster, and no production OpenShift experience is claimed. The
patterns below are the standard, documented ones a platform engineer would
use, written so they can be reviewed and then run on a real cluster
(e.g. OpenShift Local / a sandbox) unchanged in structure.

## Routes vs Ingress
OpenShift `Route` (`route.openshift.io/v1`) is the native exposure object,
handled by the HAProxy-based router. Key choices in `route.yaml`:
- `tls.termination: edge` — TLS terminates at the router; use `reencrypt`
  when the pod also serves TLS, `passthrough` for end-to-end TLS.
- `insecureEdgeTerminationPolicy: Redirect` — HTTP redirects to HTTPS
  instead of being served.
- No `host:` — the platform assigns the default apps-domain hostname,
  which keeps the same manifest portable across dev/stage/prod.

## SCCs (Security Context Constraints)
OpenShift admission is stricter than vanilla Kubernetes Pod Security
Standards. The default `restricted-v2` SCC effectively requires:
- non-root user (OpenShift assigns a random UID from the namespace range,
  so do not hard-code `runAsUser`),
- `allowPrivilegeEscalation: false`,
- drop `ALL` capabilities,
- `seccompProfile.type: RuntimeDefault`.
The demo Deployment is written to satisfy restricted-v2, and
`src/validate.py` fails CI if a change breaks any of those — catching in
Git what would otherwise fail at admission time in the cluster.

## Operators / OLM
On OpenShift, platform components (including OpenShift GitOps, the
supported Argo CD distribution) are usually installed as Operators via
Operator Lifecycle Manager (OLM): a `Subscription` in the
`openshift-operators` namespace, an `OperatorGroup`, and then the
operator's own CRs (for GitOps, the `ArgoCD` CR in `openshift-gitops`).
This lab deliberately stops at the Application/ApplicationSet layer —
the layer an application/platform team owns day to day — and assumes the
GitOps operator itself is already installed by the cluster team. That
boundary (cluster team installs operators, platform team owns GitOps
apps) is how most regulated/banking OpenShift estates are run.

## Argo CD pattern used
- **App-of-apps**: one root Application syncs `argocd/apps/`, so adding a
  service is a Git commit, not a UI click.
- **ApplicationSet** (list generator): one template generates
  dev/stage/prod Applications with per-environment namespaces.
- `automated: {prune: true, selfHeal: true}` everywhere, so Git is the
  source of truth and manual cluster edits are reverted.
- A scoped `platform` AppProject instead of `default` (the validator
  warns on `default`); in a real estate the AppProject would also pin
  allowed source repos and destination namespaces.
