# Two Identical SSDs, One Missing Mirror

**Date:** December 4, 2026

**Tags:** proxmox, zfs, storage, disk-replacement, homelab

Still-fawn has two T-FORCE 2TB SATA SSDs. Looking at the model name cannot tell us which one to remove. Linux supplies stable drive identifiers, but the physical label must be checked: the photos supplied during this maintenance showed that the printed S/N is not necessarily the same as the ATA-reported serial.

| Action once physically identified | Model | ATA-reported serial number | Linux name before shutdown |
| --- | --- | --- | --- |
| Remove the failed drive | T-FORCE 2TB | `TPBF2211070040100214` | `/dev/sdb` |
| Keep the surviving drive | T-FORCE 2TB | `TPBF2509220070101290` | `/dev/sda` |

The software identifiers end in **00214 for the failed drive** and **01290 for the survivor**. Linux names can change after a reboot; the physical position and cable order were not established.

### Physical-label mismatch discovered during replacement

The second photo shows `TPBF-250922007-1-254727`, whose prefix agrees with the surviving drive's ATA identifier. Its separately printed S/N differs. The first photo also has a printed S/N unlike either ATA identifier. This makes photo 2 the likely survivor and photo 1 the likely failed drive, but the photos do not establish an exact serial match. Do not treat that inference as a verified physical mapping or discard either drive. An additional identifying label or a controlled read-only device-identification check is needed to resolve the mismatch.

After replacement and boot, Linux confirmed that the healthy serial `TPBF2509220070101290` remained, the failed serial was absent, and the new disk was `P3-2TB`, serial `9C61027520081`. The correct disk was replaced. This post-boot check resolved the operational uncertainty without claiming that the photographed S/N matched the ATA serial.

## What had already happened

On December 2, ZFS reported the old mirror member as FAULTED with 25 read errors. We detached that member from `rpool`, leaving the healthy SSD as the pool's sole device. The failed SSD remained physically connected. The [incident record](../incidents/2026-12-02-still-fawn-faulted-ssd-detach.md) contains the before-and-after evidence and configuration-backup location.

Detaching the failed member did not restore redundancy. It also did not produce a measurable performance improvement in the passive samples collected that day. Those are separate questions from replacing failed hardware.

Before today's shutdown, a fresh check showed `rpool` ONLINE on serial `TPBF2509220070101290`, with zero read, write, or checksum errors and no known data errors. That is a status observation, not a new full-disk integrity test: the reported successful scrub was from July.

## Making the host ready for physical work

Still-fawn was running one guest, K3s VM 108, with no containers. Proxmox had five online votes and required four for quorum. Taking this one host down therefore leaves exactly the required number, assuming the other hosts remain online.

The [shutdown script](../../scripts/proxmox/shutdown-still-fawn.sh) resolves the host through the inventory, checks its hostname, and stops running guests gracefully. It refuses to force-stop a guest on timeout. Only after verifying that all guests are stopped does it request host poweroff.

VM 108 stopped successfully, the host accepted the poweroff request, and a subsequent SSH check timed out. Physical power-off must be checked at the chassis before disconnecting power or touching SATA cables; losing SSH alone does not prove the machine is electrically off.

With the chassis off and power disconnected, establish which physical SSD maps to the failed ATA serial, leave the surviving SSD installed, and install a healthy replacement. If label identifiers differ, resolve that mismatch before choosing a drive. Reconnecting the same known-failed SSD does not constitute this repair. The supplied restoration script deliberately refuses that ATA serial.

## Using the existing Flux + Job + ConfigMap pattern

We already documented this approach in the [UPS GitOps post](2026-02-15-ups-monitoring-gitops-disaster-to-opportunity.md), then extended it with a dedicated `force: true` reconciler in the [host-deployment post](2026-02-16-gitops-for-non-gitops-host-deployments.md). The disk repair follows those existing patterns:

```text
Git commit → Flux Kustomization → hashed script ConfigMap + Job
                                                        ↓ SSH
                                                   still-fawn
```

The [canonical restoration script](../../gitops/clusters/homelab/infrastructure/still-fawn-mirror/deploy/scripts/restore-mirror.sh) is mounted from a generated ConfigMap. The Job streams it over SSH using the existing SOPS-managed key Secret and a pinned public host key. It runs on another Kubernetes node, avoiding dependence on still-fawn's guest. There is no separate copy of the script to keep synchronized.

Changing the ConfigMap content changes its generated name, which changes the Job's pod template. The dedicated Flux Kustomization uses `force: true` to recreate the immutable Job when needed. This follows Flux's documented [Job reconciliation pattern](https://fluxcd.io/flux/use-cases/running-jobs/).

Disk work needs tighter replay controls than hourly configuration sync. The Job has no cleanup TTL, no automatic retry, and starts suspended in read-only inspection mode. The remote script takes a lock and refuses any unexpected pool shape or nonblank target. After restoring, the Git configuration must return to verification mode with its write confirmation cleared.

## Restoring the mirror after boot

The [GitOps maintenance instructions](../../gitops/clusters/homelab/infrastructure/still-fawn-mirror/README.md) specify the exact files and fields. Each phase is a reviewed Git change, followed by commit/push to the source watched by Flux:

1. Boot still-fawn from the survivor. Unsuspend the Job with `MIRROR_MODE: inspect`.
2. Read the Job's disk inventory and match the replacement's full physical serial.
3. Set `MIRROR_MODE: plan`, its whole-disk by-id path, and its serial. Inspect the read-only plan logs.
4. Set `MIRROR_MODE: restore` and a matching `CONFIRM_REPLACEMENT_SERIAL` to authorize writes to that specific blank replacement.
5. After reconstruction, commit `MIRROR_MODE: verify` and clear the write confirmation. Keep the completed Job as evidence.

For a repeat read-only check with otherwise unchanged configuration, change the pod's `maintenance.home/run` annotation in Git. Do not delete the Job or apply a replacement manually.

The replacement must be blank, healthy, at least as large in bytes as the surviving disk, and have the same logical sector size. A nominal “2TB” label alone does not establish the size check. The script refuses existing partitions, signatures, mounted devices, active holders, the survivor, and the failed serial. A reused disk needs separate inspection and an explicitly authorized erase; this script does not erase existing data automatically.

The restore phase writes to the replacement disk. It saves the existing partition layout and configuration, copies the survivor's partition layout to the target, generates new target GUIDs, attaches partition 3 to the existing ZFS device, and initializes partition 2 for boot. The configuration copy is **not a backup of VM data**; the December incident did not establish a fresh VM backup.

Why `attach`? The failed member was already detached, so the current pool contains a single device. OpenZFS documents that attaching a second device to a plain vdev converts it into a mirror and starts resilvering. This recovery uses that behavior; it does not add a separate top-level data vdev. [OpenZFS: zpool attach](https://openzfs.github.io/openzfs-docs/man/master/8/zpool-attach.8.html).

Bootability needs its own work. We follow Proxmox's partition-copy and ESP setup procedure, with a guard requiring the surviving disk's expected UEFI boot-tool configuration. Unexpected boot configuration stops the script for inspection. [Proxmox: changing a failed bootable device](https://pve.proxmox.com/pve-docs/pve-admin-guide.html#sysadmin_zfs_change_failed_dev).

## What counts as complete

Attaching a disk starts reconstruction; it does not establish that reconstruction finished. After the GitOps verification Job runs, inspect its result and check the guest's workloads:

```bash
bash scripts/proxmox/check-still-fawn-mirror-job.sh
bash scripts/proxmox/check-still-fawn-k3s-health.sh
```

Verification requires exactly the expected two-member mirror, all entries ONLINE with zero error counters, no known data errors, no active scrub/resilver, and the replacement ESP registered with the expected boot configuration. A later controlled boot from the replacement remains a separate test. Do not disconnect the only proven boot disk merely because the new ESP was registered.

If restoration fails partway through, inspect the state before continuing. The script refuses to rerun the partitioning workflow against a now-partitioned disk or an already-attached mirror. That refusal protects a partial recovery from being overwritten. A separate `finish-boot` mode handles an attached mirror with a valid FAT ESP; it refreshes udev metadata and initializes boot files without partitioning, formatting, or attaching again.

## What the live run caught

The first read-only plan caught two script defects: `wipefs -o` means an offset, not output columns, and `sgdisk --info` prints the full partition-type GUID rather than the short `EF00`/`BF01` codes. The corrected script uses `wipefs --output TYPE`, fails closed if that probe fails, and checks the actual GPT type GUIDs. A regression test covers both nonblank targets and failed signature probes. The corrected Flux plan completed successfully before any disk write.

The restoration Job then backed up configuration to `/root/still-fawn-before-mirror-restore-M3LiUIvQ`, copied the partition layout, randomized the replacement GUIDs, and attached its ZFS partition. Resilvering began on December 4. Formatting the new ESP succeeded, but immediate boot initialization saw stale, empty filesystem metadata and stopped. A direct `blkid -p` probe confirmed a valid FAT32 ESP with UUID `1D77-C83C`. The boot-only recovery refreshes udev metadata before initialization; it also removes stale boot-tool references to the removed drive after backing up the UUID configuration.

The first boot-only attempt installed the replacement loader and kernel files but failed during synchronization to the survivor's ESP. Both EFI filesystems subsequently passed read-only checks and contained the expected files. A concurrent diagnostic `proxmox-boot-tool status` had used the same temporary ESP mount paths as the sync hook. The inspected implementation creates and removes those paths, making that overlap a likely explanation for the transient missing-directory error. The exact race was not reproduced. Progress and inspection scripts now share the maintenance lock with boot setup; the recovery reruns only boot initialization, never partitioning or mirror attachment.

The serialized boot-only Job completed successfully. Both ESPs are configured for UEFI with kernel `6.8.12-9-pve`: survivor UUID `30A6-CF5B` and replacement UUID `1D77-C83C`. Proxmox removed the obsolete `AF03-7004` entry after saving the previous UUID configuration to `/root/still-fawn-before-boot-init-wrVKfkt4`.

Resilvering finished on December 4: **116G in 8 minutes 14 seconds, with zero errors**. Both members and `mirror-0` are ONLINE with zero read/write/checksum counters and no known data errors. The pool is 1.86T, with about 115G allocated at verification. VM 108 remained running. Both EFI filesystems passed read-only checks; their kernel, initrd, and fallback loader binaries matched the installed copies byte for byte.

The maintenance configuration returns to read-only `verify` mode with the replacement write confirmation cleared. Still-fawn's K3s node and running workloads recovered to Ready. Grafana runs on `k3s-vm-pumped-piglet-gpu`; Loki is on still-fawn. These are separate monitoring components.

Ten local tests passed for pool-topology validation, write confirmation, shell argument rejection, signature-probe failures, SSH payload delivery, Job safety settings, and ConfigMap changes propagating into the Job template. Bash syntax and Kustomize rendering passed. The pinned image was inspected for Bash/SSH and then actually ran the Jobs. Booting from the replacement alone is a separate maintenance test; synchronized files and configured ESPs do not prove firmware failover.
