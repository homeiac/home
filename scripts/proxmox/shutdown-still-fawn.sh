#!/usr/bin/env bash
# Inspect or gracefully shut down still-fawn for physical disk maintenance.
# Uses existing SSH keys, with the host address taken from the inventory.
# Usage: bash scripts/proxmox/shutdown-still-fawn.sh inspect|shutdown|verify
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mode="${1:-inspect}"
host_address="$(awk '$2 == "#" && $3 == "still-fawn" { print $1; exit }' "$SCRIPT_DIR/../../proxmox/inventory.txt")"
[[ -n "$host_address" ]] || { echo 'still-fawn missing from inventory' >&2; exit 1; }
ssh_opts=(-o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=2 -o "HostName=$host_address" -o HostKeyAlias=still-fawn.maas)
case "$mode" in
  inspect)
    ssh "${ssh_opts[@]}" root@still-fawn.maas 'bash -s' <<'REMOTE'
set -euo pipefail
[[ $(hostname -s) == still-fawn ]]
hostname
qm list
pct list
zpool status -v rpool
lsblk -d -o NAME,SIZE,MODEL,SERIAL
if [[ -f /etc/pve/corosync.conf ]]; then pvecm status; ha-manager status; fi
systemctl is-active pve-guests
REMOTE
    ;;
  shutdown)
    ssh "${ssh_opts[@]}" root@still-fawn.maas 'bash -s' <<'REMOTE'
set -euo pipefail
[[ $(hostname -s) == still-fawn ]]
# Stop each running guest gracefully. Do not force-stop a guest on timeout.
for vmid in $(qm list | awk 'NR>1 && $3 == "running" {print $1}'); do
  echo "Gracefully stopping VM $vmid"
  qm shutdown "$vmid" --timeout 180 --forceStop 0
done
for ctid in $(pct list | awk 'NR>1 && $2 == "running" {print $1}'); do
  echo "Gracefully stopping container $ctid"
  pct shutdown "$ctid" --timeout 180 --forceStop 0
done
qm list
pct list
[[ -z $(qm list | awk 'NR>1 && $3 == "running" {print $1}') ]]
[[ -z $(pct list | awk 'NR>1 && $2 == "running" {print $1}') ]]
sync
echo 'All guests stopped; scheduling host poweroff in 5 seconds.'
systemd-run --unit=still-fawn-maintenance-poweroff --on-active=5s /usr/bin/systemctl poweroff
REMOTE
    ;;
  verify)
    # Network unreachability is evidence of shutdown, not proof of power removal.
    if ssh "${ssh_opts[@]}" root@still-fawn.maas 'uptime'; then
      echo 'Host still responds to SSH.'
      exit 1
    else
      echo 'Host no longer responds to SSH; check chassis power before handling disks.'
    fi
    ;;
  *) echo 'Expected inspect, shutdown, or verify' >&2; exit 2 ;;
esac
