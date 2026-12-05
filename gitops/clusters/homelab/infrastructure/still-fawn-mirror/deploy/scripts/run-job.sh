#!/usr/bin/env bash
# Stream the Git-tracked script over authenticated SSH; no host-side code drift.
set -euo pipefail
mode=${MIRROR_MODE:-inspect}
target=${REPLACEMENT_DISK:-}
serial=${REPLACEMENT_SERIAL:-}
scripts_dir=${MIRROR_SCRIPTS_DIR:-/scripts}
case "$mode" in inspect|plan|restore|finish-boot|verify) ;; *) echo 'Invalid mode' >&2; exit 2 ;; esac
if [[ "$mode" != inspect ]]; then
  [[ "$target" =~ ^/dev/disk/by-id/(ata|nvme|scsi)-[A-Za-z0-9_.:-]+$ && ! "$target" =~ -part[0-9]+$ ]] || { echo 'Invalid replacement disk' >&2; exit 2; }
  [[ "$serial" =~ ^[A-Za-z0-9_.:-]+$ ]] || { echo 'Missing or invalid replacement serial' >&2; exit 2; }
fi
if [[ "$mode" == inspect ]]; then target=''; serial=''; fi
[[ ( "$mode" != restore && "$mode" != finish-boot ) || ${CONFIRM_REPLACEMENT_SERIAL:-} == "$serial" ]] || { echo 'Explicit matching write confirmation is required in Git' >&2; exit 2; }
exec ssh -4 -i /ssh/id_rsa -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$scripts_dir/known_hosts" \
  -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
  root@still-fawn.maas "bash -s -- --remote '$mode' '$target' '$serial'" \
  < "$scripts_dir/restore-mirror.sh"
