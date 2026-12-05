#!/usr/bin/env bash
# Recover only VM 108 in QEMU internal-error, retaining configuration/evidence.
# Existing SSH identity is used; no credentials are embedded.
# The configured GPU hook performs its normal reset and startup verification.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
host_address="$(awk '$2 == "#" && $3 == "still-fawn" {print $1; exit}' "$SCRIPT_DIR/../../proxmox/inventory.txt")"
[[ -n "$host_address" ]]
ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o "HostName=$host_address" -o HostKeyAlias=still-fawn.maas root@still-fawn.maas bash -s <<'REMOTE'
set -euo pipefail
[[ $(hostname -s) == still-fawn ]]
exec 9>/run/lock/still-fawn-k3s-recovery.lock
flock -n 9
[[ $(qm status 108) == 'status: internal-error' ]] || { echo 'Refusing: VM is not in internal-error.'; exit 1; }
[[ $(zpool list -H -o health rpool) == ONLINE ]]
backup_dir=$(mktemp -d /root/still-fawn-k3s-recovery-XXXXXXXX)
chmod 700 "$backup_dir"
cp /etc/pve/qemu-server/108.conf "$backup_dir/108.conf"
cp /var/lib/vz/snippets/gpu-reset-vm108.sh "$backup_dir/"
journalctl -b -u 108.scope --no-pager > "$backup_dir/qemu-journal.log"
journalctl -b -k --no-pager > "$backup_dir/host-kernel.log"
zpool status rpool > "$backup_dir/zpool-status.txt"
echo "Configuration and crash evidence saved: $backup_dir"
# Guest execution is halted, so a guest shutdown cannot complete.
qm stop 108 --timeout 30
[[ $(qm status 108) == 'status: stopped' ]]
qm start 108
qm status 108
REMOTE
