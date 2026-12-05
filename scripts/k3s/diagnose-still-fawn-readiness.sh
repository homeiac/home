#!/usr/bin/env bash
# Read-only readiness evidence; uses kubeconfig and the existing SSH identity.
# Modes: cluster, wait-ready, wait-pods, host, guest, qemu, gpu, previous-boot,
# console, gpu-power, shutdown-state.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export KUBECONFIG="${KUBECONFIG:-$HOME/kubeconfig}"
case "${1:-cluster}" in
  wait-pods)
    kubectl --request-timeout=50s wait pod -A --field-selector spec.nodeName=k3s-vm-still-fawn,status.phase=Running --for=condition=Ready --timeout=45s
    ;;
  wait-ready)
    kubectl --request-timeout=50s wait --for=condition=Ready node/k3s-vm-still-fawn --timeout=45s
    ;;
  cluster)
    kubectl --request-timeout=15s get node k3s-vm-still-fawn -o json | python3 -c '
import json,sys
n=json.load(sys.stdin)
print(json.dumps({"conditions":n["status"].get("conditions"),"taints":n["spec"].get("taints"),"unschedulable":n["spec"].get("unschedulable",False)},indent=2))'
    kubectl --request-timeout=15s -n kube-node-lease get lease k3s-vm-still-fawn -o jsonpath='{.spec.renewTime}{"\n"}'
    kubectl --request-timeout=15s get events -A --field-selector involvedObject.name=k3s-vm-still-fawn --sort-by=.metadata.creationTimestamp
    ;;
  host|guest|qemu|gpu|previous-boot|console|gpu-power|shutdown-state)
    host_address="$(awk '$2 == "#" && $3 == "still-fawn" {print $1; exit}' "$SCRIPT_DIR/../../proxmox/inventory.txt")"
    [[ -n "$host_address" ]]
    ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=2 -o "HostName=$host_address" -o HostKeyAlias=still-fawn.maas root@still-fawn.maas bash -s -- "$1" <<'REMOTE'
set -uo pipefail
[[ $(hostname -s) == still-fawn ]] || exit 1
date -Is
if [[ "$1" == shutdown-state ]]; then
  qm status 108
  timeout 20 qm guest exec 108 --timeout 15 -- bash -c 'systemctl is-system-running; systemctl list-jobs --no-pager; journalctl -b -k --no-pager -n 12' || true
  tail -15 /var/log/gpu-reset.log
elif [[ "$1" == console ]]; then
  timeout 12 python3 - <<'PY'
import socket
s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
s.settimeout(8)
s.connect('/var/run/qemu-server/108.serial0')
try:
    print(s.recv(32768).decode(errors='replace'))
except socket.timeout:
    print('No serial console output received.')
PY
elif [[ "$1" == host ]]; then
  uptime
  qm status 108
  pvesh get /nodes/still-fawn/qemu/108/status/current --output-format json
  zpool status rpool
  free -h
  df -h /
  cat /proc/pressure/{cpu,memory,io}
  vmstat 1 3
  ip -s link show vmbr0
  journalctl -k --since '2 hours ago' --no-pager | tail -100
elif [[ "$1" == gpu-power ]]; then
  timeout 25 qm guest exec 108 --timeout 20 -- bash -c 'cat /sys/module/amdgpu/parameters/runpm; cat /sys/bus/pci/devices/0000:01:00.0/power/{control,runtime_status}; grep -R -n -E "options amdgpu|amdgpu.runpm" /etc/modprobe.d /etc/default/grub /etc/default/grub.d 2>/dev/null; journalctl -b -1 -k --no-pager | grep -Ei "runtime|runpm|BACO|PM:|amdgpu.*error" | tail -30; journalctl -b -k --no-pager | grep -Ei "amdgpu.*(fail|error|timeout)|ring.*test" | head -25'
  tail -12 /var/log/gpu-reset.log
elif [[ "$1" == previous-boot ]]; then
  timeout 40 qm guest exec 108 --timeout 35 -- bash -c 'journalctl --list-boots --no-pager | tail -4; journalctl -b -1 -k --no-pager | grep -Ei "amdgpu|radeon|drm|fault|error|panic|watchdog|lockup|oom|reset" | tail -100; echo "=== Previous boot final messages ==="; journalctl -b -1 -k --no-pager -n 25; echo "=== Current GPU state ==="; lsmod | grep amdgpu; ls -l /dev/dri/; journalctl -b -k --no-pager | grep -Ei "amdgpu|drm.*error" | tail -30'
elif [[ "$1" == gpu ]]; then
  echo '=== IOMMU groups ==='
  ls /sys/kernel/iommu_groups/ | wc -l
  echo '=== GPU binding ==='
  lspci -nnk -s 01:00
  echo '=== GPU hook configuration and logs ==='
  qm config 108 | grep '^hookscript:' || true
  tail -60 /var/log/gpu-reset.log 2>/dev/null || true
  echo '=== GPU, memory and IOMMU kernel evidence ==='
  journalctl -b -k --no-pager | grep -Ei 'amdgpu|radeon|vfio|DMAR.*fault|IOMMU.*fault|hardware error|MCE|EDAC|oom-kill|out of memory' | tail -80
  echo '=== Possible retained guest console logs ==='
  find /var/log/pve /var/log/qemu-server -maxdepth 2 -type f -name '*108*' -print 2>/dev/null || true
elif [[ "$1" == qemu ]]; then
  echo '=== QEMU log ==='
  tail -150 /var/log/pve/qemu-server/108.log 2>/dev/null || true
  echo '=== QEMU journal ==='
  journalctl -b _PID="$(cat /var/run/qemu-server/108.pid)" --no-pager -n 150
  echo '=== VM unit journal ==='
  journalctl -b -u 108.scope --no-pager -n 100
  echo '=== Relevant host errors ==='
  journalctl -b --no-pager | grep -v 'postfix/' | grep -Ei 'QEMU\[|kvm|108.scope|out of memory|oom-kill|vfio|hardware error|I/O error' | tail -100
  echo '=== Non-secret VM hardware settings ==='
  qm config 108 | grep -E '^(agent|balloon|bios|cores|cpu|hostpci|machine|memory|numa|onboot|scsi|sockets|usb|vga|virtio)[^:]*:'
else
  timeout 25 qm guest exec 108 --timeout 20 -- bash -c 'date -Is; uptime; free -h; df -h /; cat /proc/pressure/{cpu,memory,io}; systemctl is-active k3s; journalctl -u k3s --since "30 minutes ago" --no-pager -n 100'
fi
REMOTE
    ;;
  *) echo 'Modes: cluster, wait-ready, wait-pods, host, guest, qemu, gpu, previous-boot, console, gpu-power, shutdown-state' >&2; exit 2 ;;
esac
