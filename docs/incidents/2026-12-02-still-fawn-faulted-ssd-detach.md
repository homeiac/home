# Still-fawn faulted SSD detached — 2026-12-02

At 09:32 PST, detached the faulted SSD from `rpool` at the user's request.
The pool is ONLINE on one SSD, with no mirror redundancy. The failed drive
remains physically connected; no disk wipe, reboot, or replacement was performed.

## Device identification and safeguards

- Removed member: `ata-T-FORCE_2TB_TPBF2211070040100214-part3` (`sdb3`).
  ZFS reported FAULTED with 25 read errors; the retained ZFS events date to
  November 14. This was already excluded from pool I/O before the detach.
- Surviving member: `ata-T-FORCE_2TB_TPBF2509220070101290-part3` (`sda3`).
  ONLINE with zero read/write/checksum errors; SMART passed with zero reported
  reallocated, pending, uncorrectable, and CRC errors.
- No known ZFS data errors before or after. No new scrub was run; the status
  lists a successful July 12 scrub, which is not a current full integrity check.
- Surviving disk EFI partition UUID `30A6-CF5B` is configured for UEFI with
  kernel `6.8.12-9-pve`. The host is currently booted using UEFI. No reboot
  validation was performed.
- Pool properties, dataset properties, pool cache, boot UUID configuration,
  both partition tables, and VM 108 configuration were backed up on still-fawn
  in `/root/still-fawn-mirror-before-detach-20261202-093230`.
  This is a configuration backup, not a new backup of guest data.
- The maintenance script verifies exact serials, two-member mirror topology,
  faulted/healthy states, zero survivor ZFS errors, and SMART health before
  executing `zpool detach` against the failed member's stable identifier.

## I/O verification

Passive 60-second samples of production traffic, using `/proc/diskstats`,
`/proc/stat`, I/O PSI, `vmstat`, and `zpool iostat`. No synthetic write test.
These windows have different workloads and do not establish causality.

| Metric | Before, 09:31 | After, 09:32 | Follow-up, 09:34 |
| --- | ---: | ---: | ---: |
| Host CPU I/O wait | 1.95% | 5.19% | 2.47% |
| Survivor read await | 0.67 ms | 1.52 ms | 1.36 ms |
| Survivor write await | 0.68 ms | 5.29 ms | 2.02 ms |
| Survivor write throughput | 5.55 MiB/s | 7.89 MiB/s | 3.90 MiB/s |
| Survivor busy time | 7.63% | 22.65% | 16.36% |
| Survivor average queue | 0.26 | 1.42 | 0.62 |
| Host full I/O pressure | 1.99% | 6.99% | 2.62% |

**No measurable improvement from detaching the failed SSD.** It completed
zero physical reads/writes during the baseline and first post-detach window.
The second post-detach window overlapped boot/configuration inspection and
recorded 60 reads and 3 writes on the detached physical disk; it was absent
from the ZFS pool throughout that window. Removing pool membership does not
disconnect the physical drive or its separate EFI partition.

The first post-detach window included heavier writes; the follow-up returned
closer to baseline. These results do not support blaming current I/O stalls
on the already-faulted member or claiming this change fixed them.

## Service verification and remaining observations

- VM 108 remained running with the same QEMU PID.
- Kubernetes node `k3s-vm-still-fawn` was Ready before and after.
- All running pods on the node were Ready; the before/after pod health and
  restart-count output was identical. Existing completed/failed job pods remain.
- QEMU guest agent was unresponsive before and after, so guest resource
  counters could not be collected through it. Kubernetes was checked directly.
- Final pool status reported ONLINE, zero device errors, and no known data errors.
- Recent kernel warnings showed a journald watchdog failure and
  `knowledge-index-luna` service failure at 09:25, before the detach; no new
  storage errors appeared in the inspected interval. Those service failures
  were not repaired by this storage change.
- OpenMemory lookup was attempted but its local endpoint was unavailable.

## Reusable scripts

- `scripts/proxmox/still-fawn-mirror-maintenance.sh inspect|sample|detach`
- `scripts/proxmox/check-still-fawn-k3s-health.sh`

Both scripts passed `bash -n`. The detach guard intentionally refuses a repeat
operation now that the pool no longer has the reviewed two-member mirror.
Inventory was updated to reflect the single active SSD. Replacement with a
healthy member is needed to restore mirror redundancy.

## Follow-up — December 4, 2026

The failed disk was physically replaced by P3-2TB serial `9C61027520081`.
The survivor remained installed. A Flux-managed SSH Job restored the mirror;
116G resilvered in 8 minutes 14 seconds with zero errors. Both members are
ONLINE and both EFI partitions have synchronized boot files. See the
[replacement and recovery record](../blog/2026-12-04-still-fawn-mirror-disk-replacement.md)
for the preflight fixes, boot synchronization recovery, and remaining physical
boot-failover test.
