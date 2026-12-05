#!/usr/bin/env bash
# Read-only placement and readiness of Grafana pods across the cluster.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/kubeconfig}"
kubectl --request-timeout=15s get pods -A -o json | python3 -c '
import json, sys
for pod in json.load(sys.stdin)["items"]:
    if "grafana" not in pod["metadata"]["name"]:
        continue
    ready = next((c["status"] for c in pod["status"].get("conditions", []) if c["type"] == "Ready"), "Unknown")
    print(pod["metadata"]["namespace"], pod["metadata"]["name"], "node=" + pod["spec"].get("nodeName", "unscheduled"), "phase=" + pod["status"].get("phase", "Unknown"), "ready=" + ready)
'
