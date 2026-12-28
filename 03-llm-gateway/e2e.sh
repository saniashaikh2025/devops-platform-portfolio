#!/usr/bin/env bash
# Deploys the gateway on the current cluster, then breaks things and checks the answers.
set -euo pipefail
cd "$(dirname "$0")"
ns=llm-gateway

search_key=$(openssl rand -hex 24)
support_key=$(openssl rand -hex 24)
hash() { printf %s "$1" | sha256sum | cut -d' ' -f1; }

kubectl apply -f k8s/namespace.yaml
# Only the hashes go into the cluster.
kubectl -n $ns create secret generic teams --dry-run=client -o yaml \
  --from-literal=teams.json="{\"teams\": {
    \"search\": {\"key_sha256\": \"$(hash "$search_key")\", \"daily_tokens\": 3000},
    \"support\": {\"key_sha256\": \"$(hash "$support_key")\", \"daily_tokens\": 100000}}}" \
  | kubectl apply -f -
kubectl apply -k k8s
for d in budget-store provider-primary provider-backup gateway; do
  kubectl -n $ns rollout status deployment/$d --timeout=3m
done

kubectl delete pod client --ignore-not-found
kubectl run client --image=llm-gateway:1.0.0 --image-pull-policy=IfNotPresent --command -- sleep 3600
kubectl wait --for=condition=Ready pod/client --timeout=1m
check() {
  kubectl exec -i client -- env SEARCH_KEY="$search_key" SUPPORT_KEY="$support_key" \
    python - "$1" < check.py
}
stop() {
  kubectl -n $ns scale deployment/"$1" --replicas=0
  kubectl -n $ns wait --for=delete pod -l app="$1" --timeout=1m
}

echo "== 300 requests at once must not spend more than the budget"
check budget

echo "== Both gateway replicas took part"
for pod in $(kubectl -n $ns get pod -l app=gateway -o name); do
  count=$(kubectl -n $ns logs "$pod" | grep -c '"team": "search", "outcome": "answered"')
  echo "$pod answered $count"
  [ "$count" -gt 0 ]
done

echo "== The providers and the budgets must not be reachable around the gateway"
check bypass

echo "== The primary provider goes away"
stop provider-primary
check fallback

echo "== The budget store goes away"
stop budget-store
check store-down
