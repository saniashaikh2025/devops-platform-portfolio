# 01. DORA metrics service on Kubernetes

A small Python API that takes a list of deployments and returns the four DORA
delivery metrics: deployment frequency, lead time, change failure rate and time
to restore. It ships as a container with a Helm chart, and every change is
tested on a real, throwaway Kubernetes cluster in GitHub Actions.

**Skills:** Python (FastAPI), Docker, Kubernetes, Helm, GitHub Actions, Trivy,
Prometheus metrics

## How it fits together

```mermaid
flowchart LR
    push[Push or pull request] --> test[Lint and unit tests]
    test --> image[Build image]
    image --> scan[Trivy scan]
    scan --> kind[Install chart on a kind cluster]
    kind --> smoke[Smoke test the running API]
```

## Try it

Run the tests:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Run it on a local cluster. This needs Docker,
[kind](https://kind.sigs.k8s.io/), kubectl and Helm:

```bash
docker build -t dora-metrics:1.0.0 .
kind create cluster --name lab
kind load docker-image dora-metrics:1.0.0 --name lab
helm install dora chart --namespace dora --create-namespace --wait
./smoke-test.sh
```

The smoke test posts [`sample.json`](sample.json) and prints:

```json
{"deployments":4,"deployments_per_day":0.571,"median_lead_time_hours":4.0,"change_failure_rate":0.5,"median_restore_hours":1.5,"unresolved_failures":1}
```

Remove everything with `kind delete cluster --name lab`.

## Design decisions

- **The service stores nothing.** Each request carries its own data, so any
  replica can answer and scaling out is safe. The cost is that the caller has to
  keep the deployment history.
- **The autoscaler owns the replica count.** The Deployment leaves out
  `replicas`, so a Helm upgrade does not undo a scale-up.
- **Rollouts keep full capacity.** `maxUnavailable: 0`, a readiness probe and a
  short `preStop` pause mean old pods leave only after new ones are ready.
- **Memory has a limit, CPU does not.** A memory leak should be contained. A CPU
  limit would slow requests even when the node is idle.
- **The container has few rights.** It runs as a non-root user with a read-only
  filesystem, no Linux capabilities and no Kubernetes API token.
- **The image leaves pip out.** The Trivy scan found high-severity issues in
  libraries bundled with pip, which the service never uses while running.
- **Unknown URLs share one metric label.** Otherwise a scanner probing random
  paths could create an unlimited number of Prometheus series.

## Limits

- A plain kind cluster has no metrics server, so the autoscaler is installed but
  does not scale there.
- The network policy needs a cluster network plugin that enforces it.
- There is no login on the API. Put it behind a gateway before exposing it.
