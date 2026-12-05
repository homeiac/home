#!/usr/bin/env bash
# Exercise reboot gates with fake Proxmox commands; never contact a real host.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fixture=$(mktemp -d)
trap 'rm -rf "$fixture"' EXIT
mkdir "$fixture/bin"
export FIXTURE="$fixture"
awk "/<<'REMOTE'/ {body=1;next} body && /^REMOTE$/ {exit} body {print}" \
  "$SCRIPT_DIR/../fix-still-fawn-amdgpu-runtime-pm.sh" |
  sed -e "s|/run/lock/still-fawn-k3s-recovery.lock|$fixture/recovery.lock|g" \
      -e "s|/root/still-fawn-amdgpu-runtime-pm.configured|$fixture/configured|g" > "$fixture/remote.sh"
cat > "$fixture/bin/mock" <<'MOCK'
#!/usr/bin/env bash
set -euo pipefail
case "${0##*/}" in
  hostname) echo still-fawn ;;
  flock) [[ "$CASE" != locked ]] ;;
  qm)
    case "$1" in
      list)
        echo 'VMID NAME STATUS'
        echo '108 k3s stopped'
        [[ "$CASE" != other-vm ]] || echo '999 other running'
        ;;
      status) [[ "$CASE" != running ]] && echo 'status: stopped' || echo 'status: running' ;;
      *) echo 'Unexpected qm mutation' >&2; exit 99 ;;
    esac ;;
  pct)
    echo 'VMID STATUS'
    [[ "$CASE" != container ]] || echo '999 running'
    ;;
  pvecm)
    [[ "$CASE" != quorum-unavailable ]] || exit 1
    echo 'Total votes: 5'
    echo 'Quorum: 4'
    if [[ "$CASE" == inquorate ]]; then echo 'Quorate: No'; else echo 'Quorate: Yes'; fi
    if [[ "$CASE" == weighted ]]; then echo '0x00000001 2 host (local)';
    elif [[ "$CASE" != missing-local ]]; then echo '0x00000001 1 host (local)'; fi
    ;;
  zpool) [[ "$CASE" != degraded ]] && echo ONLINE || echo DEGRADED ;;
  systemctl) echo "$*" >> "$FIXTURE/reboots" ;;
esac
MOCK
chmod +x "$fixture/bin/mock"
for tool in hostname flock qm pct pvecm zpool systemctl; do ln -s mock "$fixture/bin/$tool"; done
export PATH="$fixture/bin:$PATH"
for CASE in allowed locked other-vm container quorum-unavailable inquorate weighted missing-local degraded running no-receipt; do
  export CASE
  rm -f "$fixture/reboots" "$fixture/configured"
  [[ "$CASE" == no-receipt ]] || echo configured > "$fixture/configured"
  result=0
  bash "$fixture/remote.sh" reboot-stopped > "$fixture/output" 2>&1 || result=$?
  if [[ "$CASE" == allowed ]]; then
    if [[ "$result" != 0 ]] || [[ ! -f "$fixture/reboots" ]] || [[ $(cat "$fixture/reboots") != reboot ]]; then
      cat "$fixture/output"; echo "FAIL: $CASE" >&2; exit 1
    fi
  else
    if [[ "$result" == 0 ]] || [[ -e "$fixture/reboots" ]]; then
      cat "$fixture/output"; echo "FAIL: $CASE" >&2; exit 1
    fi
  fi
  echo "PASS: $CASE"
done
