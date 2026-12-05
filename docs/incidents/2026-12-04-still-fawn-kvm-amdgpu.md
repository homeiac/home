# Still-fawn K3s VM halt and AMD runtime power mitigation

All incident times below are December 4, 2026, PST.

## Evidence

At 17:22:19, VM 108's QEMU process logged `kvm run failed Bad address`
and entered `internal-error`. Its final Kubernetes lease renewal was
17:22:17; Kubernetes marked the node unreachable at 17:23:08. The host
remained reachable and the newly restored ZFS mirror was ONLINE with zero
device errors and no known data errors.

The guest's previous-boot kernel journal showed AMD RX 580 BACO runtime
power management enabled, repeated GART/UVD/VCE initialization roughly
every 30 seconds through 17:22:10, and warnings about `pm_runtime_work`.
These observations implicate GPU runtime power transitions, but do not
decode the faulting guest instruction or prove the original KVM failure's
root cause.

Restarting the VM recovered Kubernetes but left the GPU unusable: the
guest reported SMU firmware initialization failures, `amdgpu_irq_put`
warnings, and PCI probe error -22. `/dev/dri/renderD128` was absent.

## Recovery and mitigation

1. Preserved VM configuration, GPU hook, QEMU journal, host kernel journal
   and ZFS status on the host in
   `/root/still-fawn-k3s-recovery-xIjWglEr`.
2. Stopped the halted VM and started it using its existing GPU hook.
3. Backed up guest module configuration and kernel evidence in
   `/root/amdgpu-runtime-pm-before-l0WGfzOo` inside VM 108.
4. Added `/etc/modprobe.d/amdgpu-passthrough.conf` inside the guest:

   ```text
   options amdgpu runpm=0
   ```

5. Rebuilt the initramfs for `6.8.0-151-generic`.
6. Checked that no other guest was running, Proxmox retained quorum with
   this host absent, and `rpool` was ONLINE. Requested a clean VM shutdown.
   Proxmox's 90-second wait timed out, but the VM subsequently stopped;
   no forced stop was used for this second shutdown.
7. Rebooted the host to recover GPU hardware state and load the new setting.

The module option disables AMD runtime power management, retaining GPU
passthrough and potentially increasing idle power consumption. See the
[kernel module-parameter documentation](https://www.kernel.org/doc/html/v6.10/gpu/amdgpu/module-parameters.html).

## Verification

By 19:02, all four Kubernetes nodes were Ready and all 12 running pods on
still-fawn passed their Ready checks. Inside VM 108, the loaded AMD driver
reported `runpm=0`, `/dev/dri/renderD128` existed, and K3s was active.
The existing GPU recovery hook also confirmed successful initialization at
19:02:25 and cleared its retry counter. The guest journal contained only the
initial 19:01:03 GART initialization,
with none of the previous 30-second repetition during the initial follow-up
window. No QEMU failure was logged in the new host boot. This establishes
service recovery and active mitigation, not proof of long-term stability or
the original fault's precise cause.

All three scripts passed Bash syntax validation during recovery.

## Reusable tooling

The publication version adds a shared recovery lock, checks the local
node's actual vote count before reboot, and requires a successful configure
receipt for `reboot-stopped`. These guards are tested with mocked host tools;
publishing them does not reboot the recovered host again.

Run `bash scripts/proxmox/tests/test-still-fawn-reboot-guards.sh` to exercise
the allowed reboot path and ten refusal cases without contacting the host.

- `scripts/k3s/diagnose-still-fawn-readiness.sh`: read-only evidence.
- `scripts/proxmox/recover-still-fawn-k3s.sh`: guarded recovery of VM 108
  specifically when QEMU reports `internal-error`.
- `scripts/proxmox/fix-still-fawn-amdgpu-runtime-pm.sh`: configure, guarded
  host reboot, and verification.

Configuration backups are not VM-data backups. No repository secrets were
added. OpenMemory lookup was attempted but localhost:8080 was unavailable.

## Rollback

Restore the prior guest module configuration from the guest backup (the
new file did not exist before this change), rebuild the active kernel's
initramfs, and arrange a controlled reboot. This re-enables the suspected
runtime-power transition path; retain the mitigation unless evidence calls
for rollback.
