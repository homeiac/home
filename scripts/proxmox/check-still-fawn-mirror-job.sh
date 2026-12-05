#!/usr/bin/env bash
# Read-only status/logs for the Flux-owned mirror-maintenance Job.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/kubeconfig}"
kubectl --request-timeout=15s -n flux-system get kustomization flux-system
kubectl --request-timeout=15s -n flux-system get kustomization still-fawn-mirror-deploy
kubectl --request-timeout=15s -n kube-system get job still-fawn-mirror-maintenance -o wide
kubectl --request-timeout=15s -n kube-system get pods -l job-name=still-fawn-mirror-maintenance -o wide
suspended=$(kubectl --request-timeout=15s -n kube-system get job still-fawn-mirror-maintenance -o jsonpath='{.spec.suspend}')
if [[ "$suspended" == true ]]; then
  echo 'Maintenance Job is suspended; no execution logs are expected.'
  exit 0
fi
kubectl --request-timeout=15s -n kube-system logs job/still-fawn-mirror-maintenance --all-containers --tail=200
