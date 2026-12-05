#!/usr/bin/env bash
# Local fallback for the same canonical script delivered by Flux's ConfigMap.
# Normal maintenance uses the GitOps Job; this wrapper never duplicates its code.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export MIRROR_INVENTORY="$SCRIPT_DIR/../../proxmox/inventory.txt"
exec bash "$SCRIPT_DIR/../../gitops/clusters/homelab/infrastructure/still-fawn-mirror/deploy/scripts/restore-mirror.sh" "$@"
