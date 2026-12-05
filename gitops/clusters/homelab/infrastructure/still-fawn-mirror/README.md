# Still-fawn mirror maintenance through Flux

This follows the existing [ConfigMap + SSH blog](../../../../../docs/blog/2026-02-15-ups-monitoring-gitops-disaster-to-opportunity.md) and [dedicated Flux Job Kustomization blog](../../../../../docs/blog/2026-02-16-gitops-for-non-gitops-host-deployments.md). The [disk-replacement record](../../../../../docs/blog/2026-12-04-still-fawn-mirror-disk-replacement.md) identifies the physical disks.

The canonical script lives in `deploy/scripts/restore-mirror.sh`. Kustomize generates a ConfigMap from the script files. Its content hash changes the Job's pod template when code changes. The dedicated `still-fawn-mirror-deploy` Flux Kustomization has `force: true`, so Flux can recreate the immutable Job. The root Kustomization includes that child reconciler, not the Job directly.

The initial Job was **suspended and read-only (`inspect`)** until the user installed the replacement. After boot, inspection confirmed the survivor remained and the failed disk had been replaced by `ata-P3-2TB_9C61027520081`. The Git history records each approved execution phase; check `deploy/job.yaml` for the current phase.

December 4 result: 116G resilvered in 8 minutes 14 seconds with zero errors. Both mirror members are ONLINE and both EFI partitions contain verified boot files. The committed mode is now `verify`, with write confirmation cleared. Booting from the replacement alone remains untested.

## Execution through Git

1. Replace failed serial `TPBF2211070040100214` and boot still-fawn from surviving serial `TPBF2509220070101290`.
2. In `deploy/job.yaml`, set `suspend: false`, retaining `MIRROR_MODE: inspect`. Commit and push the reviewed change to the repository/branch watched by Flux. Existing `flux-system` watches `ssh://git@github.com/homeiac/home`, branch `master`; verify the push destination, since this checkout's `origin` currently uses an Entire transport.
3. Flux runs the SSH inspection. Read logs with `bash scripts/proxmox/check-still-fawn-mirror-job.sh`. Match the new disk's full serial and whole-disk `/dev/disk/by-id/...` path.
4. In Git, set `MIRROR_MODE: plan`, `REPLACEMENT_DISK`, and `REPLACEMENT_SERIAL`; change the pod annotation `maintenance.home/run` to a new descriptive run identifier. Commit and push. Read the read-only plan's Job logs.
5. After reviewing the plan, set `MIRROR_MODE: restore` and set `CONFIRM_REPLACEMENT_SERIAL` to exactly the new serial. Commit and push. This step partitions the selected **blank** disk, restores the mirror, and installs boot files. It saves configuration first but does not back up guest data.
6. After resilvering, change `MIRROR_MODE: verify`, clear `CONFIRM_REPLACEMENT_SERIAL`, update the run identifier, commit and push. Verify the Job succeeds, then check K3s workloads. If the resilver is still running, verify fails without changing disks; rerun later by changing the annotation in Git.
7. Leave the committed mode at `verify` with the restore confirmation cleared. Retain the completed Job for evidence. Booting from the replacement is a separate controlled test.

For every commit, follow repository secret scanning and issue-reference rules. Do not manually apply these manifests or create ad-hoc Jobs; Flux owns this workflow. No SSH private key belongs in the ConfigMap. The existing SOPS-managed `kube-system/proxmox-ssh-key` Secret supplies `id_rsa`.

## Replay and partial failures

- No `ttlSecondsAfterFinished`: garbage collection would let Flux recreate the Job.
- `backoffLimit: 0` and `restartPolicy: Never`: no automatic Pod retry for a failed operation. Kubernetes still cannot guarantee exactly-once external side effects.
- A host-side `flock` prevents overlapping restore invocations. Exact topology and blank-disk checks refuse a destructive repeat, including after partial completion.
- Boot setup and verification wait up to 30 seconds for that lock; monitoring queries use a nonblocking lock and skip EFI inspection when maintenance is active. `proxmox-boot-tool status` itself mounts EFI partitions, so it must not overlap synchronization.
- A changed script ConfigMap or pod template can recreate the Job under `force: true`. Keep restore enabled only for the reviewed operation, then return to verify.
- If the SSH connection drops, do not infer success or blindly retry. Inspect the pool and boot configuration. A partial restore deliberately needs recovery based on its actual state.
- If the mirror is already attached and the new ESP is confirmed FAT, use the separate `finish-boot` mode with the matching serial confirmation. It validates the exact mirror, permits an active resilver, refreshes udev metadata, initializes boot files, and removes stale boot UUID entries after saving a configuration copy. It never partitions, formats, or attaches a device. Return to `verify` and clear the write confirmation afterwards.
- `wait: false` lets the suspended Job exist without holding the parent reconciliation unready. Flux Ready means manifests applied; **Job Complete and its logs** determine operation success.

## Transport and prerequisites

The Job avoids the Kubernetes node on still-fawn. It needs another schedulable node, cluster DNS resolution for `still-fawn.maas`, and IPv4 TCP/22 reachability. Unlike the old blog's historical IP workaround, this configuration preserves the repository's current FQDN rule. Run `bash scripts/proxmox/check-mirror-job-prereqs.sh` before unsuspending; it lists nodes, checks Secret key names without revealing key data, and queries DNS from an existing Pod.

SSH host-key checking is strict. `deploy/scripts/known_hosts` contains the public Ed25519 host key from the laptop's existing trusted entry, used during the shutdown connection. A host-key mismatch stops the Job; do not disable verification.

Image: `dtzar/helm-kubectl:3.19.1`, a fixed version. `scripts/proxmox/verify-mirror-job-image.py` checks the registry tag and looks for Bash/SSH in the Linux amd64 layers. This checks image contents without executing the container; live Pod startup remains a deployment check.

Local fallback: `scripts/proxmox/restore-still-fawn-mirror.sh` streams the **same canonical script** over SSH. Prefer the GitOps Job for this maintenance; the fallback does not create a second implementation.
