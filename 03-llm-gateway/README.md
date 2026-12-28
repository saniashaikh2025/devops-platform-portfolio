# 03. LLM gateway with token budgets and fallback

One address in front of several model providers. Applications call it instead of
calling a provider. It checks the team's key, stops a team that has used up its
daily tokens, and moves to a backup provider when the first one fails.

**Skills:** Python, FastAPI, Redis protocol (Valkey), LLM cost control,
Kubernetes NetworkPolicy, Prometheus metrics, Docker, GitHub Actions, Trivy

Why this topic: in the
[State of FinOps 2026 survey](https://www.linuxfoundation.org/press/state-of-finops-survey-ai-value-and-skills-top-priorities-as-finops-matures-across-technology-value-98-manage-ai-90-saas-64-licensing-48-data-center-1),
98% of respondents said they manage AI spend, up from 31% two years earlier.

## How it fits together

```mermaid
flowchart LR
    app[Application] -- team key --> gw[Gateway, 2 replicas]
    gw -- reserve, then settle --> store[(Valkey<br/>daily token budgets)]
    gw -- first choice --> p1[Primary provider]
    gw -. on failure .-> p2[Backup provider]
    gw --> m[Prometheus metrics<br/>tokens and cost by team]
```

| Endpoint | What it does |
|---|---|
| `POST /v1/chat/completions` | Answers a chat request in the OpenAI format |
| `GET /v1/budget` | Shows what the calling team has used today |
| `GET /metrics` | Tokens, cost, refusals and provider failures |

## Try it

Run the tests:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Run it on a local cluster. This needs Docker,
[kind](https://kind.sigs.k8s.io/), kubectl and openssl:

```bash
docker build -t llm-gateway:1.0.0 .
kind create cluster --name lab
kind load docker-image llm-gateway:1.0.0 --name lab
./e2e.sh
```

`e2e.sh` sends 300 requests at once from one team, checks that the budget holds
across both replicas, then switches off the primary provider and finally the
budget store. The providers are [small stand-ins](demo/provider.py), so nothing
here calls a real model or costs money.

Remove everything with `kind delete cluster --name lab`.

## Design decisions

- **Tokens are reserved before the call and corrected after it.** Counting only
  afterwards would let many parallel requests spend the same remaining tokens.
- **The reservation is one atomic `INCRBY`.** Both replicas share the counter, so no
  lock is needed. A refused request puts its tokens back, so for a moment a small
  request can be refused although it would fit. That errs on the cheap side.
- **No budget store, no answers.** When Valkey is down the gateway returns 503. An
  outage should not turn into unlimited spending.
- **Only failures that another provider can fix cause a fallback:** timeouts, rate
  limits, server errors and wrong credentials. A bad request stays a bad request.
- **A provider that just failed is tried last for 15 seconds,** so callers do not
  wait for the same timeout again and again.
- **Unknown request options are refused.** `n: 5` would multiply the cost without
  showing in the estimate.
- **Only hashes of the team keys are stored,** and prompts and answers are never
  logged.
- **A network policy blocks the way around the gateway.** Other pods cannot reach
  the providers or the budgets directly.

## Limits

- The estimate assumes three bytes per token. Text that uses more tokens than that
  can push a team slightly over its budget before the real count is recorded.
- A call that times out may still be billed by the provider, but it is not charged
  to the team.
- Budgets live in memory. If Valkey restarts, the day's count starts again.
- No streaming, tool calls or images.
- The gateway does not check whether the backup model answers as well as the first.
- Prices in `providers.json` are made up for the demo.
