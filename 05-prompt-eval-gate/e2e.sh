#!/usr/bin/env bash
# Tries three prompts on the current cluster and checks which one ends up live.
set -euo pipefail
cd "$(dirname "$0")"
k() { kubectl -n prompt-gate "$@"; }
live() { k get configmap prompt-live -o jsonpath='{.data.prompt\.txt}' | sha256sum | cut -c1-12; }
expect() { # expect CODE FILE
  local code=0
  ./promote.sh "$2" || code=$?
  echo "exit code $code, expected $1"
  [ "$code" = "$1" ]
}

kubectl apply -k k8s
k create configmap prompt-live --from-file=prompt.txt=prompts/live.txt
k rollout status deployment/model --timeout=10m
before=$(live)

echo "== The live prompt tested against itself must show no difference"
expect 0 prompts/live.txt
[ "$(live)" = "$before" ]

echo "== A shorter prompt that lost its rules must be blocked"
expect 1 prompts/shorter.txt
[ "$(live)" = "$before" ]

echo "== A prompt with examples goes live"
expect 0 prompts/examples.txt
[ "$(live)" != "$before" ]
after=$(live)

echo "== Without a model there is no verdict, and nothing changes"
k scale deployment/model --replicas=0
k wait --for=delete pod -l app=model --timeout=2m
expect 2 prompts/live.txt
[ "$(live)" = "$after" ]
