#!/usr/bin/env bash
# Calls the running service through a port-forward and checks the answer.
set -euo pipefail
cd "$(dirname "$0")"
release="${1:-dora}"
namespace="${2:-dora}"

kubectl -n "$namespace" port-forward "service/$release" 18080:80 >/dev/null &
trap 'kill $!' EXIT

curl -fsS --retry 10 --retry-delay 1 --retry-all-errors http://localhost:18080/healthz
echo
report=$(curl -fsS -H 'Content-Type: application/json' -d @sample.json http://localhost:18080/v1/report)
echo "$report"
grep -q '"change_failure_rate":0.5' <<<"$report"
echo "Smoke test passed"
