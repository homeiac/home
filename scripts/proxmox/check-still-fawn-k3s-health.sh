#!/usr/bin/env bash
# Read-only Kubernetes health check for workloads on still-fawn's VM.
# Authentication is read from the existing kubeconfig, never embedded here.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/kubeconfig}"
kubectl --request-timeout=15s get nodes -o wide
kubectl --request-timeout=15s get pods -A -o json | python3 -c '
import json, sys
for p in json.load(sys.stdin)["items"]:
    if "still-fawn" not in p["spec"].get("nodeName", ""):
        continue
    s=p["status"]
    ready=next((c["status"] for c in s.get("conditions",[]) if c["type"]=="Ready"), "Unknown")
    print(p["metadata"]["namespace"],p["metadata"]["name"],s.get("phase"),"ready="+ready,"restarts="+str(sum(c.get("restartCount",0) for c in s.get("containerStatuses",[]))))
'
