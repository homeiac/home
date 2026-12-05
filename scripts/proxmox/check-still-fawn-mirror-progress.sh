#!/usr/bin/env bash
# Read-only resilver and boot status, including when the Flux Job has exited.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
host_address="$(awk '$2 == "#" && $3 == "still-fawn" {print $1; exit}' "$SCRIPT_DIR/../../proxmox/inventory.txt")"
[[ -n "$host_address" ]] || { echo 'still-fawn missing from inventory' >&2; exit 1; }
ssh -o BatchMode=yes -o ConnectTimeout=10 -o "HostName=$host_address" \
  -o HostKeyAlias=still-fawn.maas root@still-fawn.maas 'bash -s' <<'REMOTE'
set -euo pipefail
[[ $(hostname -s) == still-fawn ]]
zpool status -v rpool
zpool list rpool
# boot-tool queries mount ESPs under the same paths used by initialization.
# Do not let a monitoring query race boot-file synchronization.
if ! flock -n /run/lock/still-fawn-mirror-restore.lock proxmox-boot-tool status; then
  echo 'Boot status query skipped while mirror maintenance holds the lock.'
fi
qm status 108
REMOTE
