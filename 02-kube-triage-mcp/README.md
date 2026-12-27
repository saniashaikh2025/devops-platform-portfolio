# 02. Kubernetes triage tools for AI agents (MCP)

An [MCP](https://modelcontextprotocol.io) server that lets an AI agent find out
why a pod is failing, without giving it the power to change anything. The agent
gets three read-only tools. Kubernetes permissions, a network policy, credential
masking and an audit log limit what those tools can do and show.

**Skills:** Python, Model Context Protocol, agentic AI guardrails, Kubernetes
RBAC and NetworkPolicy, Docker, GitHub Actions, Trivy

## How it fits together

```mermaid
flowchart LR
    agent[AI agent] -- MCP through a port-forward --> server
    subgraph cluster
        server[Triage server<br/>namespace check, masking, audit log]
        server -- read-only Role --> api[Kubernetes API]
        api --> shop[shop namespace]
    end
```

| Tool | What the agent gets |
|---|---|
| `list_unhealthy_pods` | Pods with a problem, the likely reason and a next step |
| `explain_pod` | One pod's findings, images, resource settings and recent events |
| `pod_logs` | The newest log lines, with credentials masked |

## Try it

Run the tests:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

Run it on a local cluster. This needs Docker,
[kind](https://kind.sigs.k8s.io/) and kubectl:

```bash
docker build -t kube-triage-mcp:1.0.0 .
kind create cluster --name lab
kind load docker-image kube-triage-mcp:1.0.0 --name lab
./e2e.sh
```

`e2e.sh` deploys [a small shop](demo/shop.yaml) with one healthy workload and
three broken ones. It then calls the tools the way an agent would and checks
the answers.

To connect your own agent, keep this running and add
`http://localhost:18080/mcp` to it as a Streamable HTTP server:

```bash
kubectl -n kube-triage port-forward service/kube-triage 18080:80
```

Remove everything with `kind delete cluster --name lab`.

## Design decisions

- **Kubernetes enforces the limits, not the prompt.** The server's Role can only
  read pods, logs and events in one namespace. If an agent is tricked into trying
  more, the API refuses. The check in the code only gives a clearer error.
- **No access to Secrets, and no environment variables in answers.** Both often
  hold credentials that an agent does not need to explain a crash.
- **Logs are masked before they are cut.** Cutting first could leave half of a
  password that no longer matches a pattern.
- **Logs are labelled as untrusted.** Anyone who can write a log line could try to
  give the agent instructions. The label helps, but the read-only Role is what
  limits the damage.
- **The diagnosis is plain code.** The same pod always gives the same finding, it
  is easy to test, and `OOMKilled` is reported instead of the vaguer
  `CrashLoopBackOff`.
- **Every call is logged as JSON,** including the refused ones.

## Limits

- Masking covers common credential formats. It cannot catch every secret.
- The server has no login. The network policy blocks other pods, so access depends
  on who may use `kubectl port-forward`.
- The end-to-end check plays the agent with a script. No language model is part of
  the tests.
- The network policy needs a cluster network plugin that enforces it.
