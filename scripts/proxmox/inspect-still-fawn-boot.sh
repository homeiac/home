#!/usr/bin/env bash
# Read-only EFI filesystem and boot-hook diagnosis in a private mount namespace.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
host_address="$(awk '$2 == "#" && $3 == "still-fawn" {print $1; exit}' "$SCRIPT_DIR/../../proxmox/inventory.txt")"
[[ -n "$host_address" ]]
ssh -o BatchMode=yes -o ConnectTimeout=10 -o "HostName=$host_address" \
  -o HostKeyAlias=still-fawn.maas root@still-fawn.maas 'unshare --mount --propagation private bash -s' <<'REMOTE'
set -euo pipefail
[[ $(hostname -s) == still-fawn ]]
exec 9>/run/lock/still-fawn-mirror-restore.lock
flock -n 9 || { echo 'Mirror maintenance is active; defer EFI inspection.' >&2; exit 1; }
proxmox-boot-tool status
for serial in T-FORCE_2TB_TPBF2509220070101290 P3-2TB_9C61027520081; do
  device="/dev/disk/by-id/ata-${serial}-part2"
  echo "=== $device ==="
  blkid -p "$device"
  fsck.fat -n "$device" || true
  esp_mount=$(mktemp -d)
  mount -o ro "$device" "$esp_mount"
  find "$esp_mount" -maxdepth 5 -printf '%y %s %P\n' | sort
  checked=0
  for boot_file in "$esp_mount"/EFI/proxmox/*/vmlinuz-* "$esp_mount"/EFI/proxmox/*/initrd.img-*; do
    [[ -f "$boot_file" ]] || continue
    cmp "$boot_file" "/boot/$(basename "$boot_file")"
    echo "Verified against /boot: $(basename "$boot_file")"
    checked=$((checked + 1))
  done
  [[ "$checked" -ge 2 ]]
  cmp "$esp_mount/EFI/BOOT/BOOTX64.EFI" /usr/lib/systemd/boot/efi/systemd-bootx64.efi
  echo 'Fallback EFI loader matches the installed systemd-boot binary.'
  df -h "$esp_mount"
  umount "$esp_mount"
  rmdir "$esp_mount"
done
echo '=== boot-helper processes ==='
ps -eo pid,comm,args | grep -E '[p]roxmox-boot-tool|[z]z-proxmox-boot' || true
echo '=== boot hook ==='
sed -n '/^status()/,/^}/p' /usr/sbin/proxmox-boot-tool
sed -n '430,475p' /usr/sbin/proxmox-boot-tool
grep -n -E 'MOUNTROOT|rmdir' /usr/sbin/proxmox-boot-tool
echo '=== recent storage kernel messages ==='
journalctl -k --since '15 minutes ago' --no-pager | grep -Ei 'FAT-fs|I/O error|ata[0-9].*(error|fail)|sda.*error|sdb.*error' || true
REMOTE
