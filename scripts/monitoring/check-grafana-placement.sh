#!/usr/bin/env bash
# Read-only pod placement and readiness; defaults to Grafana.
# Usage: check-grafana-placement.sh [grafana tempo loki ...]
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/kubeconfig}"
kubectl --request-timeout=15s get pods -A -o json | python3 -c '
import json, sys
names = sys.argv[1:] or ["grafana"]
for pod in json.load(sys.stdin)["items"]:
    if not any(name in pod["metadata"]["name"] for name in names):
        continue
    ready = next((c["status"] for c in pod["status"].get("conditions", []) if c["type"] == "Ready"), "Unknown")
    print(pod["metadata"]["namespace"], pod["metadata"]["name"], "node=" + pod["spec"].get("nodeName", "unscheduled"), "phase=" + pod["status"].get("phase", "Unknown"), "ready=" + ready)
' "$@"
