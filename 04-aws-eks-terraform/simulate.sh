#!/usr/bin/env bash
# Runs the real AWS provider against a simulated AWS (moto) on this machine.
# Plans both environments in full, then builds, re-checks and removes the network.
set -euo pipefail
cd "$(dirname "$0")"

port=5005
export AWS_ENDPOINT_URL="http://127.0.0.1:$port"
export AWS_ACCESS_KEY_ID=simulated AWS_SECRET_ACCESS_KEY=simulated
unset AWS_PROFILE AWS_SESSION_TOKEN

work=$(mktemp -d)
moto_server -H 127.0.0.1 -p "$port" >"$work/moto.log" 2>&1 &
server=$!
trap 'kill "$server" 2>/dev/null || true; rm -rf "$work"' EXIT

for _ in $(seq 30); do
  curl -fsS "$AWS_ENDPOINT_URL/moto-api/" >/dev/null 2>&1 && break
  sleep 1
done
# Stops here if the port belongs to something else, rather than using it.
kill -0 "$server"

check() {
  local environment=$1 plan="$work/$1-plan.txt"
  local args=(-input=false -no-color -var-file="environments/$environment.tfvars"
    -state="$work/$environment.tfstate" -target=module.network)

  echo "== plan everything"
  terraform plan -input=false -no-color -var-file="environments/$environment.tfvars" \
    -state="$work/$environment-empty.tfstate" >"$plan" || { cat "$plan"; return 1; }
  grep '^Plan:' "$plan"

  echo "== build the network"
  terraform apply -auto-approve "${args[@]}" | grep -A20 -E '^Apply complete|Error'

  echo "== a second plan must find nothing to change"
  terraform plan -detailed-exitcode "${args[@]}" >"$plan" || { cat "$plan"; return 1; }

  echo "== remove it"
  terraform destroy -auto-approve "${args[@]}" | grep -A20 -E '^Destroy complete|Error'
}

# A child shell for each environment, so that set -e still stops it on a failure.
pids=()
for environment in dev prod; do
  (check "$environment") >"$work/$environment.log" 2>&1 &
  pids+=($!)
done

failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
for environment in dev prod; do sed "s/^/$environment: /" "$work/$environment.log"; done
((failed == 0)) || exit 1

echo "All simulated checks passed."
