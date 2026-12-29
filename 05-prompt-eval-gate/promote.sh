#!/usr/bin/env bash
# promote.sh FILE: tests a new prompt in the cluster and makes it live only if it passes.
# Exit codes: 0 live now, 1 blocked, 2 no verdict.
set -euo pipefail
file=$(realpath "$1")
cd "$(dirname "$0")"
k() { kubectl -n prompt-gate "$@"; }
trap 'exit 2' ERR  # A failing kubectl is not a verdict.

name=prompt-$(sha256sum "$file" | cut -c1-12)
version=$(k get configmap prompt-live -o jsonpath='{.metadata.resourceVersion}')

# The tested text cannot be edited afterwards.
k create configmap "$name" --from-file=prompt.txt="$file" --dry-run=client -o json \
  | jq '.immutable = true' | k apply -f - > /dev/null

job=$(sed "s/NAME/$name/" k8s/gate-job.yaml | k create -f - -o name)
finished=
for _ in $(seq 200); do
  finished=$(k get "$job" -o jsonpath='{.status.conditions[?(@.status=="True")].type}')
  case "$finished" in *Complete*|*Failed*) break ;; esac
  sleep 5
done
k logs "$job" || true
code=$(k get pod -l "job-name=${job#*/}" \
  -o jsonpath='{.items[0].status.containerStatuses[0].state.terminated.exitCode}')
[ "$code" = 1 ] && exit 1
[ "$code" = 0 ] || exit 2

# The version makes this fail if somebody else changed the live prompt during the test.
k get configmap "$name" -o json \
  | jq --arg v "$version" \
    '{apiVersion, kind, data, metadata: {name: "prompt-live", namespace: .metadata.namespace, resourceVersion: $v}}' \
  | k replace -f - > /dev/null
echo "$name is live"
