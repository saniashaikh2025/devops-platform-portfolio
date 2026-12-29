# 05. Prompt test gate for an AI feature

A prompt is one text file, but changing it can break an AI feature as badly as a
bad code release. This gate tests a new prompt against the live one, on the same
questions and the same model, and makes it live only if it passes.

**Skills:** Python, LLM evaluation, llama.cpp, Kubernetes Jobs and ConfigMaps,
Docker, GitHub Actions, Trivy

Why this topic: in LangChain's
[2027 State of Agent Engineering](https://www.langchain.com/state-of-agent-engineering?report=2027)
survey, 87% of teams said they run evaluations, but only 12% were very confident
that they can detect a drop in quality in production.

## How it fits together

```mermaid
flowchart LR
    dev[New prompt] --> job[Gate job]
    live[(Live prompt)] --> job
    cases[50 labelled alerts] --> job
    job -- both prompts --> model[Small open model<br/>on llama.cpp]
    job -- passed --> live
    job -- blocked --> stop[Live prompt stays]
```

The example feature reads an infrastructure alert and names its kind: capacity,
network, storage, access or release. The model is Qwen2.5 1.5B Instruct, running
on CPU inside the cluster.

| Result | Exit code | What happens |
|---|---|---|
| Passed | 0 | The new prompt goes live |
| Blocked | 1 | The live prompt stays, and the job lists every case that changed |
| No verdict | 2 | The live prompt stays, because the test could not be completed |

## What happened in the test run

GitHub Actions runs all four on a temporary Kubernetes cluster:

| New prompt | Correct, live | Correct, new | Result |
|---|---|---|---|
| The live prompt against itself | 43 of 50 | 43 of 50 | Passed |
| [A shorter one](prompts/shorter.txt) that lost its rules | 43 of 50 | 0 of 50 | Blocked |
| [One with examples](prompts/examples.txt) | 43 of 50 | 48 of 50 | Went live |
| Any prompt while the model is down | | | No verdict |

The shorter prompt scored 0 because it asks for a brief explanation, so the model
answered in sentences instead of one word. A program that expects one of the five
words would have failed on every alert.

## Try it

Run the tests:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Run it on a local cluster. This needs Docker,
[kind](https://kind.sigs.k8s.io/), kubectl, jq and about 1.1 GB for the model:

```bash
docker build -t prompt-eval-gate:1.0.0 .
kind create cluster --name lab
kind load docker-image prompt-eval-gate:1.0.0 --name lab
./e2e.sh
```

To test your own prompt, run `./promote.sh my-prompt.txt`. Remove everything with
`kind delete cluster --name lab`.

## Design decisions

- **The new prompt is compared with the live one, not only with a fixed score.**
  A fixed score alone would let a prompt through that is worse than today's.
- **Three rules decide.** The new prompt must get at least 60% right, may lose at
  most one case overall, and may not break any of the five cases marked critical,
  such as a failed database backup.
- **No verdict is not a pass.** If the model does not answer, nothing changes.
- **What was tested is what goes live.** Each prompt is stored in a ConfigMap that
  cannot be edited and is named after a hash of its text.
- **Two people cannot overwrite each other.** If the live prompt changed during the
  test, Kubernetes refuses the promotion.
- **The model file and the server image are pinned by checksum,** so the model does
  not change between two runs.

## Limits

- I wrote both the 50 cases and the examples in the better prompt, and some of them
  are alike, so 48 of 50 says little about real alerts.
- A difference of one or two cases can be chance. A real gate needs more cases,
  taken from real use.
- The gate checks one-word answers. Free text needs a different way of scoring.
- Nothing reads the live prompt here. A real application would load it from the
  `prompt-live` ConfigMap.
- Anyone who may edit that ConfigMap directly can skip the gate. A real cluster
  would allow only the pipeline to change it.
