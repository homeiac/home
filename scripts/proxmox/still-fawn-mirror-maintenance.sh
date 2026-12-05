#!/usr/bin/env bash
# Inspect, sample I/O, or detach the specifically identified failed rpool SSD.
# Uses existing SSH key authentication; no credentials are embedded or needed.
# Usage: bash scripts/proxmox/still-fawn-mirror-maintenance.sh inspect|sample|detach
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mode="${1:-inspect}"
case "$mode" in inspect|sample|detach) ;; *) echo 'Expected inspect, sample, or detach' >&2; exit 2 ;; esac
host_address="$(awk '$2 == "#" && $3 == "still-fawn" { print $1; exit }' "$SCRIPT_DIR/../../proxmox/inventory.txt")"
[[ -n "$host_address" ]] || { echo 'Host missing from inventory' >&2; exit 1; }
ssh -o BatchMode=yes -o ConnectTimeout=10 -o "HostName=$host_address" \
  -o HostKeyAlias=still-fawn.maas root@still-fawn.maas "bash -s -- $mode" <<'REMOTE'
set -euo pipefail
mode="$1"
failed=ata-T-FORCE_2TB_TPBF2211070040100214-part3
survivor=ata-T-FORCE_2TB_TPBF2509220070101290-part3
section() { printf '\n### %s\n' "$*"; }
date -Is
if [[ "$mode" == inspect ]]; then
  section 'Pool topology and capacity'
  zpool status -v rpool
  zpool list rpool
  section 'Boot configuration'
  proxmox-boot-tool status
  lsblk -o NAME,SIZE,SERIAL,FSTYPE,UUID,MOUNTPOINTS /dev/sda /dev/sdb
  section 'Guest status'
  qm list
  qm config 108 | grep -E '^(name|scsi[0-9]|virtio[0-9]|agent|boot):'
  section 'Available monitoring tools'
  command -v iostat vmstat python3 || true
  section 'Host resource and network state'
  free -h
  ip -s link
  section 'Recent kernel errors'
  journalctl -k --since '30 minutes ago' -p warning --no-pager | tail -80
  section 'Guest resource state'
  timeout 25 qm guest exec 108 --timeout 20 -- /bin/sh -c 'uptime; free -m; cat /proc/pressure/io; cat /proc/pressure/memory; df -h /; cat /proc/diskstats' || true
elif [[ "$mode" == sample ]]; then
  # A 60-second passive window: no synthetic writes or load on production.
  section 'Pool status'
  zpool status -v rpool
  section 'Concurrent CPU, disk latency, and ZFS sampling (60 seconds)'
  tmpdir=$(mktemp -d)
  trap 'rm -rf "$tmpdir"' EXIT
  vmstat -w 5 13 > "$tmpdir/vmstat" &
  zpool iostat -v -l -q -y rpool 5 12 > "$tmpdir/zpool" &
  if command -v iostat >/dev/null; then iostat -x -y 5 12 > "$tmpdir/iostat" & fi
  python3 - <<'PY' > "$tmpdir/summary"
import json, time
from pathlib import Path
def sample():
    cpu = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:]))
    disks = {p[2]: list(map(int, p[3:])) for l in Path('/proc/diskstats').read_text().splitlines() if (p := l.split())[2] in ('sda', 'sdb')}
    pressure = {p[0]: dict(x.split('=') for x in p[1:]) for l in Path('/proc/pressure/io').read_text().splitlines() if (p := l.split())}
    return time.monotonic(), cpu, disks, pressure
a = sample()
time.sleep(60)
b = sample()
elapsed = b[0] - a[0]
cpu = [y-x for x,y in zip(a[1], b[1])]
out = {'seconds': elapsed, 'cpu_iowait_pct': 100*cpu[4]/sum(cpu[:8]), 'cpu_idle_pct': 100*cpu[3]/sum(cpu[:8]), 'disks': {}}
for name, current in b[2].items():
    d = [y-x for x,y in zip(a[2][name], current)]
    out['disks'][name] = {'reads': d[0], 'writes': d[4], 'read_mib_s': d[2]/2048/elapsed, 'write_mib_s': d[6]/2048/elapsed, 'read_await_ms': d[3]/d[0] if d[0] else None, 'write_await_ms': d[7]/d[4] if d[4] else None, 'busy_pct': d[9]/elapsed/10, 'avg_queue': d[10]/elapsed/1000}
out['io_pressure_pct'] = {k: (int(b[3][k]['total'])-int(a[3][k]['total']))/elapsed/10000 for k in a[3]}
print(json.dumps(out, indent=2))
PY
  wait
  for file in summary vmstat zpool iostat; do
    if [[ -f "$tmpdir/$file" ]]; then section "$file"; cat "$tmpdir/$file"; fi
  done
  section 'Guest after sample'
  timeout 25 qm guest exec 108 --timeout 20 -- /bin/sh -c 'uptime; cat /proc/pressure/io; cat /proc/pressure/memory; df -h /' || true
elif [[ "$mode" == detach ]]; then
  # Fail closed unless exactly the reviewed two-member mirror remains present.
  status=$(zpool status -P rpool)
  printf '%s\n' "$status"
  printf '%s\n' "$status" | grep -Eq 'mirror-0[[:space:]]+DEGRADED'
  printf '%s\n' "$status" | grep -Eq "$failed[[:space:]]+FAULTED"
  printf '%s\n' "$status" | grep -Eq "$survivor[[:space:]]+ONLINE[[:space:]]+0[[:space:]]+0[[:space:]]+0"
  [[ "$(printf '%s\n' "$status" | grep -c '/dev/disk/by-id/')" == 2 ]]
  printf '%s\n' "$status" | grep -q 'errors: No known data errors'
  [[ "$(lsblk -dn -o SERIAL /dev/disk/by-id/ata-T-FORCE_2TB_TPBF2509220070101290)" == TPBF2509220070101290 ]]
  smartctl -H /dev/disk/by-id/ata-T-FORCE_2TB_TPBF2509220070101290 | grep -q PASSED
  # Preserve pool, boot, partition and VM configuration before the topology change.
  backup="/root/still-fawn-mirror-before-detach-$(date +%Y%m%d-%H%M%S)"
  mkdir -m 700 "$backup"
  zpool status -P rpool > "$backup/zpool-status.txt"
  zpool get all rpool > "$backup/zpool-properties.txt"
  zfs get -r all rpool > "$backup/zfs-properties.txt"
  cp /etc/pve/qemu-server/108.conf "$backup/108.conf"
  cp /etc/kernel/proxmox-boot-uuids "$backup/proxmox-boot-uuids"
  cp /etc/zfs/zpool.cache "$backup/zpool.cache"
  sfdisk --dump /dev/disk/by-id/ata-T-FORCE_2TB_TPBF2509220070101290 > "$backup/survivor-partitions.txt"
  sfdisk --dump /dev/disk/by-id/ata-T-FORCE_2TB_TPBF2211070040100214 > "$backup/failed-partitions.txt"
  echo "Configuration backup: $backup"
  # Detach only the faulted member, by stable serial; never wipe the disk.
  zpool detach rpool "$failed"
  zpool status -v rpool
  qm status 108
fi
REMOTE
