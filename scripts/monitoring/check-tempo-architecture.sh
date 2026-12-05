#!/usr/bin/env bash
# Read-only Tempo deployment, service, storage, and mounted ConfigMap discovery.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/kubeconfig}"
kubectl --request-timeout=15s -n monitoring get deployment photo-tempo -o json | python3 -c '
import json,sys
d=json.load(sys.stdin); s=d["spec"]["template"]["spec"]
print(json.dumps({"replicas":d["spec"].get("replicas"),"containers":[{k:c.get(k) for k in ("name","image","args","ports","volumeMounts")} for c in s["containers"]],"volumes":s.get("volumes"),"nodeSelector":s.get("nodeSelector")},indent=2))
'
kubectl --request-timeout=15s -n monitoring get services,pvc -o wide | rg 'NAME|tempo'
if [[ $# -gt 0 ]]; then
  kubectl --request-timeout=15s -n monitoring get configmap "$1" -o jsonpath='{.data}'
fi
