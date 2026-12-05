#!/usr/bin/env bash
# Disable guest AMD runtime power cycling; reboot host only after guarded checks.
# SSH authentication uses the existing identity. No embedded credentials.
# Modes: configure, reboot, reboot-stopped (after completed shutdown), verify.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mode="${1:-verify}"
[[ "$mode" =~ ^(configure|reboot|reboot-stopped|verify)$ ]]
host_address="$(awk '$2 == "#" && $3 == "still-fawn" {print $1; exit}' "$SCRIPT_DIR/../../proxmox/inventory.txt")"
[[ -n "$host_address" ]]
ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o "HostName=$host_address" -o HostKeyAlias=still-fawn.maas root@still-fawn.maas bash -s -- "$mode" <<'REMOTE'
set -euo pipefail
[[ $(hostname -s) == still-fawn ]]
exec 9>/run/lock/still-fawn-k3s-recovery.lock
flock -n 9 || { echo 'Another VM recovery is active.' >&2; exit 1; }
receipt=/root/still-fawn-amdgpu-runtime-pm.configured
case "$1" in
configure)
  guest_script=$(cat <<'GUEST'
set -euo pipefail
[[ $(hostname -s) == k3s-vm-still-fawn ]]
backup_dir=$(mktemp -d /root/amdgpu-runtime-pm-before-XXXXXXXX)
chmod 700 "$backup_dir"
cp -a /etc/modprobe.d "$backup_dir/"
journalctl -b -1 -k --no-pager > "$backup_dir/previous-kernel.log"
journalctl -b -k --no-pager > "$backup_dir/current-kernel.log"
printf '%s\n' '# Avoid RX 580 BACO suspend/resume cycles in the passthrough VM.' 'options amdgpu runpm=0' > /etc/modprobe.d/amdgpu-passthrough.conf
update-initramfs -u -k "$(uname -r)"
echo "Guest backup: $backup_dir"
cat /etc/modprobe.d/amdgpu-passthrough.conf
GUEST
)
  result=$(qm guest exec 108 --timeout 120 -- bash -c "$guest_script")
  printf '%s\n' "$result" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r.get("out-data","")); print(r.get("err-data","")); sys.exit(r.get("exitcode",1))'
  # Permit reboot-stopped only after configuration and initramfs creation succeeded.
  date -Is > "$receipt"
  ;;
reboot|reboot-stopped)
  # No other workload may be interrupted, and losing this vote must retain quorum.
  qm list | awk 'NR>1 && $1 != 108 && $3 != "stopped" {bad=1} END {exit bad}'
  pct list | awk 'NR>1 && $2 != "stopped" {bad=1} END {exit bad}'
  pvecm status | awk '/Total votes:/ {total=$3} /^Quorum:/ {quorum=$2} /^Quorate:/ {quorate=$2} /\(local\)/ {local_votes=$2} END {if (quorate != "Yes" || !total || !quorum || !local_votes || total-local_votes<quorum) exit 1}'
  [[ $(zpool list -H -o health rpool) == ONLINE ]]
  if [[ "$1" == reboot ]]; then
    result=$(qm guest exec 108 --timeout 15 -- grep -Fx 'options amdgpu runpm=0' /etc/modprobe.d/amdgpu-passthrough.conf)
    printf '%s\n' "$result" | python3 -c 'import json,sys; sys.exit(json.load(sys.stdin).get("exitcode",1))'
    qm shutdown 108 --timeout 90
  else
    [[ -s "$receipt" ]] || { echo 'No successful configuration receipt; run configure first.' >&2; exit 1; }
  fi
  [[ $(qm status 108) == 'status: stopped' ]]
  echo 'VM is stopped; rebooting host to recover GPU hardware state.'
  systemctl reboot
  ;;
verify)
  uptime
  qm status 108
  [[ $(qm status 108) == 'status: running' ]]
  result=$(timeout 25 qm guest exec 108 --timeout 20 -- bash -c 'set -e; test "$(cat /sys/module/amdgpu/parameters/runpm)" = 0; test -c /dev/dri/renderD128; systemctl is-active --quiet k3s; echo "runpm=0, GPU render device present, k3s active"; uptime; cat /sys/bus/pci/devices/0000:01:00.0/power/{control,runtime_status}; journalctl -b -k --no-pager | grep -Ei "runtime pm|BACO|amdgpu.*(error|fail)|PCIE GART" | tail -20')
  printf '%s\n' "$result" | python3 -c 'import json,sys; r=json.load(sys.stdin); print(r.get("out-data","")); print(r.get("err-data","")); sys.exit(r.get("exitcode",1))'
  echo '=== Current boot QEMU errors ==='
  journalctl -b -u 108.scope --no-pager | grep -Ei 'error|fail' || true
  tail -12 /var/log/gpu-reset.log
  ;;
esac
REMOTE
