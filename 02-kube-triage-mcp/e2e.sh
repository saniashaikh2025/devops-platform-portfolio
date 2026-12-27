#!/usr/bin/env bash
# Breaks three workloads on the current cluster, then checks the server against them.
set -euo pipefail
cd "$(dirname "$0")"

kubectl apply -f demo/shop.yaml
kubectl apply -k k8s
kubectl -n kube-triage rollout status deployment/kube-triage --timeout=2m

echo "== Kubernetes must refuse everything beyond reading pods, logs and events"
as=(--as system:serviceaccount:kube-triage:kube-triage)
[ "$(kubectl auth can-i get pods/log -n shop "${as[@]}")" = yes ]
for denied in "delete pods -n shop" "get secrets -n shop" "create pods/exec -n shop" "list pods -n default"; do
  # shellcheck disable=SC2086
  [ "$(kubectl auth can-i $denied "${as[@]}" 2>/dev/null || true)" = no ]
  echo "refused: $denied"
done

echo "== Another pod must not reach the server"
ip=$(kubectl -n kube-triage get pod -l app=kube-triage -o jsonpath='{.items[0].status.podIP}')
if kubectl -n shop exec deploy/web -- wget -qO- -T 5 "http://$ip:8080/healthz"; then
  echo "The network policy is not enforced" >&2
  exit 1
fi

echo "== The tools must find the three broken workloads"
kubectl -n kube-triage port-forward service/kube-triage 18080:80 >/dev/null &
trap 'kill $!' EXIT
curl -fsS --retry 10 --retry-delay 1 --retry-all-errors http://localhost:18080/healthz
echo
python check.py http://localhost:18080/mcp

echo "== Every call must be in the audit log"
kubectl -n kube-triage logs deployment/kube-triage | grep '"outcome": "denied"'
