#!/usr/bin/env bash
# Read-only cluster checks for the Flux SSH maintenance Job; never reveal key data.
set -euo pipefail
export KUBECONFIG="${KUBECONFIG:-$HOME/kubeconfig}"
kubectl --request-timeout=15s get nodes -o wide
kubectl --request-timeout=15s -n kube-system get secret proxmox-ssh-key \
  -o go-template='{{.metadata.namespace}}/{{.metadata.name}} keys:{{range $key, $value := .data}} {{$key}}{{end}}{{"\n"}}'
kubectl --request-timeout=15s -n kube-system get configmap coredns \
  -o go-template='{{index .data "Corefile"}}{{"\n"}}'
# Query from an existing cluster Pod; do not create an unmanaged test workload.
kubectl --request-timeout=15s -n kube-system exec deployment/local-path-provisioner -- \
  /bin/sh -c 'nslookup -type=A still-fawn.maas'
