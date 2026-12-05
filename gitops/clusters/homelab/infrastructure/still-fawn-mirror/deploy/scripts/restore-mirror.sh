#!/usr/bin/env bash
# Restore still-fawn's detached boot mirror using a blank, healthy replacement.
# SSH uses existing keys; no passwords or tokens are required.
# Run from this checkout on the laptop. inspect and plan never write disks.
# Usage:
#   bash scripts/proxmox/restore-still-fawn-mirror.sh inspect
#   bash scripts/proxmox/restore-still-fawn-mirror.sh plan /dev/disk/by-id/ata-NEW SERIAL
#   bash scripts/proxmox/restore-still-fawn-mirror.sh restore /dev/disk/by-id/ata-NEW SERIAL
#   bash scripts/proxmox/restore-still-fawn-mirror.sh finish-boot /dev/disk/by-id/ata-NEW SERIAL
#   bash scripts/proxmox/restore-still-fawn-mirror.sh verify /dev/disk/by-id/ata-NEW SERIAL
# restore partitions the selected blank disk; supplying its serial is explicit consent.
# Nonblank disks and the old failed serial are refused, not automatically erased.
set -euo pipefail
fail() { echo "ERROR: $*" >&2; exit 1; }
check_no_signatures() {
  local signatures
  signatures=$(wipefs --no-act --noheadings --output TYPE "$1") || fail 'Cannot inspect replacement signatures'
  [[ -z "$signatures" ]] || fail 'Replacement has existing signatures; no automatic wipe is allowed'
}
remote=false
if [[ ${1:-} == --remote ]]; then remote=true; shift; fi
mode=${1:-inspect}
target=${2:-}
expected_serial=${3:-}
case "$mode" in inspect|plan|restore|finish-boot|verify) ;; *) fail 'Expected inspect, plan, restore, finish-boot, or verify' ;; esac
[[ $# -le 3 ]] || fail 'Too many arguments'
if [[ "$mode" != inspect ]]; then
  [[ "$target" =~ ^/dev/disk/by-id/(ata|nvme|scsi)-[A-Za-z0-9_.:-]+$ ]] || fail 'Supply a stable whole-disk by-id path'
  [[ ! "$target" =~ -part[0-9]+$ ]] || fail 'Supply a whole disk, not a partition'
  [[ "$expected_serial" =~ ^[A-Za-z0-9_.:-]+$ ]] || fail 'Supply the replacement disk serial'
fi
if [[ "$mode" == inspect ]]; then target=''; expected_serial=''; fi
if [[ "$remote" == false ]]; then
  inventory=${MIRROR_INVENTORY:?Use scripts/proxmox/restore-still-fawn-mirror.sh from the repository}
  host_address="$(awk '$2 == "#" && $3 == "still-fawn" {print $1; exit}' "$inventory")"
  [[ -n "$host_address" ]] || fail 'still-fawn missing from inventory'
  # Arguments above allow no shell metacharacters; quote each for the remote shell.
  exec ssh -o BatchMode=yes -o ConnectTimeout=10 -o "HostName=$host_address" \
    -o HostKeyAlias=still-fawn.maas root@still-fawn.maas \
    "bash -s -- --remote '$mode' '$target' '$expected_serial'" < "${BASH_SOURCE[0]}"
fi
[[ $(hostname -s) == still-fawn && $EUID == 0 ]] || fail 'Must run as root on still-fawn'
export LC_ALL=C
if [[ "$mode" == restore || "$mode" == finish-boot || "$mode" == verify ]]; then
  command -v flock >/dev/null || fail 'Missing flock'
  exec 9>/run/lock/still-fawn-mirror-restore.lock
  # A brief status query may own the lock; wait without overlapping its ESP mounts.
  flock -w 30 9 || fail 'Another maintenance operation held the lock for over 30 seconds'
fi
source_serial=TPBF2509220070101290
failed_serial=TPBF2211070040100214
source_disk=/dev/disk/by-id/ata-T-FORCE_2TB_${source_serial}
source_part=${source_disk}-part3
for tool in zpool lsblk blkid sgdisk smartctl proxmox-boot-tool wipefs blockdev python3; do
  command -v "$tool" >/dev/null || fail "Missing $tool"
done
if [[ "$mode" == inspect ]]; then
  lsblk -d -o NAME,SIZE,MODEL,SERIAL
  lsblk -o NAME,FSTYPE,UUID,PARTTYPE,MOUNTPOINTS "$source_disk"
  for esp in /dev/disk/by-id/ata-*-part2; do blkid -p "$esp"; done
  ls -l /dev/disk/by-id/ata-* /dev/disk/by-id/nvme-* 2>/dev/null || true
  zpool status -v rpool
  sgdisk --info=2 "$source_disk"
  sgdisk --info=3 "$source_disk"
  flock -n /run/lock/still-fawn-mirror-restore.lock proxmox-boot-tool status || fail 'Boot status unavailable or maintenance in progress'
  exit 0
fi
[[ -b "$source_disk" && -b "$target" ]] || fail 'Source or replacement is absent'
[[ $(lsblk -dn -o TYPE "$target") == disk ]] || fail 'Replacement is not a whole disk'
[[ $(lsblk -dn -o SERIAL "$source_disk") == "$source_serial" ]] || fail 'Survivor serial mismatch'
actual_serial=$(lsblk -dn -o SERIAL "$target" | xargs)
[[ "$actual_serial" == "$expected_serial" ]] || fail 'Replacement serial does not match supplied serial'
[[ "$actual_serial" != "$source_serial" && "$actual_serial" != "$failed_serial" ]] || fail 'Refusing healthy survivor or known failed disk'
[[ $(readlink -f "$target") != "$(readlink -f "$source_disk")" ]] || fail 'Target aliases the survivor'
status=$(zpool status -P rpool)
printf '%s\n' "$status"
# Validate the exact pool shape; refuse unexpected top-level vdevs or errors.
printf '%s\n' "$status" | python3 -c '
import sys
mode, source, target = sys.argv[1:]
s = sys.stdin.read()
rows = [line.split() for line in s.split("config:",1)[1].split("errors:",1)[0].splitlines() if line.strip()]
rows = [r for r in rows if r[0] != "NAME"]
expected = ["rpool", "mirror-0", source, target + "-part3"] if mode in ("verify", "finish-boot") else ["rpool", source]
if sorted(r[0] for r in rows) != sorted(expected):
    sys.exit("Unexpected pool topology; inspect before proceeding")
if any(r[1:5] != ["ONLINE", "0", "0", "0"] or (r[5:] and not (mode == "finish-boot" and r[0] == target + "-part3" and r[5:] == ["(resilvering)"])) for r in rows):
    sys.exit("Pool contains unhealthy devices or error counters")
if "errors: No known data errors" not in s or ("in progress" in s and mode != "finish-boot"):
    sys.exit("Pool has errors or an active scrub/resilver; retry after inspection/completion")
' "$mode" "$source_part" "$target"
finish_boot() {
  local esp="${target}-part2" source_uuid target_uuid boot_backup
  [[ $(blkid -p -s TYPE -o value "$esp") == vfat ]] || fail 'Replacement ESP is not actually FAT; no automatic reformat'
  [[ $(lsblk -dn -o PARTTYPE "$esp") == c12a7328-f81f-11d2-ba4b-00a0c93ec93b ]] || fail 'Replacement partition 2 is not an ESP'
  source_uuid=$(blkid -p -s UUID -o value "${source_disk}-part2")
  target_uuid=$(blkid -p -s UUID -o value "$esp")
  [[ -n "$source_uuid" && -n "$target_uuid" && "$source_uuid" != "$target_uuid" ]] || fail 'ESP UUIDs missing or duplicated'
  proxmox-boot-tool status | grep -F "$source_uuid" | grep -q 'configured with: uefi' || fail 'Survivor boot configuration changed'
  umask 077
  boot_backup=$(mktemp -d /root/still-fawn-before-boot-init-XXXXXXXX)
  cp /etc/kernel/proxmox-boot-uuids "$boot_backup/"
  echo "Boot configuration backup: $boot_backup"
  # Refresh the udev database after mkfs before boot-tool reads lsblk metadata.
  udevadm trigger --action=change "/sys/class/block/$(basename "$(readlink -f "$esp")")"
  udevadm settle
  [[ $(lsblk -dn -o FSTYPE "$esp") == vfat ]] || fail 'udev filesystem metadata not ready; retry finish-boot after inspection'
  proxmox-boot-tool init "$esp"
  # Drop stale UUID entries for physically removed EFI partitions after backup.
  proxmox-boot-tool clean
  proxmox-boot-tool refresh
  proxmox-boot-tool status
}
if [[ "$mode" == finish-boot ]]; then
  finish_boot
  echo 'Replacement boot files initialized; wait for resilver and run verify.'
  exit 0
fi
if [[ "$mode" == verify ]]; then
  proxmox-boot-tool status
  esp_uuid=$(blkid -s UUID -o value "${target}-part2")
  [[ -n "$esp_uuid" ]] && grep -Fxq "$esp_uuid" /etc/kernel/proxmox-boot-uuids || fail 'Replacement ESP is not registered'
  proxmox-boot-tool status | grep -F "$esp_uuid" | grep -q 'configured with: uefi' || fail 'Replacement boot configuration missing'
  echo 'Two-member mirror ONLINE, zero errors, no active resilver; replacement ESP registered.'
  echo 'Physical boot from the replacement disk remains a separate maintenance test.'
  exit 0
fi
[[ $(blockdev --getsize64 "$target") -ge $(blockdev --getsize64 "$source_disk") ]] || fail 'Replacement is smaller than survivor'
[[ $(blockdev --getss "$target") == "$(blockdev --getss "$source_disk")" ]] || fail 'Logical sector sizes differ'
[[ $(lsblk -nr -o NAME "$target" | wc -l) -eq 1 ]] || fail 'Replacement has partitions or mapped children; use a blank disk'
[[ -z $(lsblk -nr -o MOUNTPOINTS "$target" | tr -d '[:space:]') ]] || fail 'Replacement is mounted or swap'
[[ -z $(ls "/sys/class/block/$(basename "$(readlink -f "$target")")/holders") ]] || fail 'Replacement has active holders'
check_no_signatures "$target"
for device in $(zpool status -LP | awk '$1 ~ /^\/dev\// {print $1}'); do
  [[ $(readlink -f "$device") != "$(readlink -f "$target")" ]] || fail 'Replacement belongs to an imported pool'
done
smartctl -H "$source_disk"
smartctl -H "$target"
sgdisk --verify "$source_disk"
# lsblk returns GPT type GUIDs; sgdisk --info does not print its short EF00/BF01 codes.
[[ $(lsblk -dn -o PARTTYPE "${source_disk}-part2") == c12a7328-f81f-11d2-ba4b-00a0c93ec93b ]] || fail 'Source partition 2 is not an ESP'
[[ $(lsblk -dn -o PARTTYPE "$source_part") == 6a898cc3-1dd2-11b2-99a6-080020736631 ]] || fail 'Source partition 3 is not ZFS'
source_esp_uuid=$(blkid -s UUID -o value "${source_disk}-part2")
[[ -n "$source_esp_uuid" ]] || fail 'Source ESP UUID missing'
boot_status=$(proxmox-boot-tool status)
printf '%s\n' "$boot_status"
printf '%s\n' "$boot_status" | grep -F "$source_esp_uuid" | grep -q 'configured with: uefi' || fail 'Expected systemd-boot UEFI configuration; inspect before proceeding'
printf 'Survivor: %s\nReplacement: %s (serial %s)\n' "$source_disk" "$target" "$actual_serial"
echo 'Plan: back up configuration, copy partition layout, randomize target GUIDs, attach partition 3, initialize ESP partition 2.'
[[ "$mode" == restore ]] || exit 0
umask 077
backup=$(mktemp -d /root/still-fawn-before-mirror-restore-XXXXXXXX)
printf '%s\n' "$status" > "$backup/zpool-status.txt"
printf '%s\n' "$boot_status" > "$backup/boot-status.txt"
printf '%s %s\n' "$target" "$actual_serial" > "$backup/replacement.txt"
sgdisk --backup="$backup/survivor-gpt.bin" "$source_disk"
cp /etc/kernel/proxmox-boot-uuids "$backup/"
cp /etc/pve/qemu-server/108.conf "$backup/"
echo "Configuration backup: $backup (not a guest-data backup)"
# Only the replacement receives partition writes. Do not use zpool add or -f.
sgdisk "$source_disk" --replicate="$target"
sgdisk --randomize-guids "$target"
blockdev --rereadpt "$target"
udevadm settle
[[ -b "${target}-part2" && -b "${target}-part3" ]] || fail 'New partition links missing; inspect before continuing'
zpool attach rpool "$source_part" "${target}-part3"
proxmox-boot-tool format "${target}-part2"
finish_boot
zpool status -v rpool
proxmox-boot-tool status
echo 'Mirror attached. Run verify after resilver completes; redundancy is not confirmed yet.'
echo 'If any step failed, inspect the current state before recovery; restore intentionally refuses a partial rerun.'
