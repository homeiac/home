# A Healthy Mirror, a Halted VM, and a GPU Waking Every 30 Seconds

**Date:** December 4, 2026

**Tags:** proxmox, k3s, amdgpu, gpu-passthrough, incident-response

Still-fawn's replacement SSD had finished resilvering. Both mirror members
were ONLINE, with zero ZFS errors. Later that evening, its Kubernetes node
was NotReady. The timing made storage an obvious place to look, but the
evidence pointed elsewhere.

The physical host was reachable. VM 108 still had a QEMU process. Yet the
guest was no longer executing: Proxmox reported `internal-error`, and the
guest agent could not respond. Kubernetes had lost its heartbeat.

## Following the failure across layers

All times here are PST on December 4.

| Time | Observation |
| --- | --- |
| 17:22:17 | Last Kubernetes lease renewal from still-fawn |
| 17:22:19 | QEMU logged `kvm run failed Bad address` |
| 17:23:08 | Kubernetes marked the node unreachable |

The Kubernetes message was precise: `Kubelet stopped posting node status`.
It explained the NotReady state, but not why the guest had stopped. QEMU's
error moved the investigation down to the virtualization layer.

Checking the host prevented an easy misdiagnosis. The repaired pool was
still ONLINE with no known data errors. The network bridge had no reported
packet errors. Neither observation identified the crash trigger, but neither
supported blaming the replacement disk.

## A restart recovered K3s and exposed the GPU problem

Before restarting anything, we saved the VM configuration, GPU hook, QEMU
journal, host kernel journal and pool status. The halted guest could not
perform a clean shutdown, so recovery required stopping and starting VM 108.

Kubernetes returned to Ready. The RX 580 did not recover with it.

Guest logs reported SMU firmware initialization failures, warnings in
`amdgpu_irq_put`, and PCI probe error `-22`. The render device
`/dev/dri/renderD128` was missing. A Ready Kubernetes node therefore did not
mean every passed-through device was healthy.

With the guest agent available again, we could read the previous boot's
kernel journal. It showed AMD's BACO runtime power management enabled.
GART, UVD and VCE initialization messages repeated approximately every
30 seconds, right up to 17:22:10. The kernel also warned about
`pm_runtime_work` consuming excessive CPU time.

That made GPU power transitions a credible trigger. It did not prove that
the faulting instruction belonged to `amdgpu`, nor did it establish the
precise mechanism behind QEMU's invalid-address failure.

## Keeping the passed-through GPU awake

The mitigation was to disable AMD runtime power management inside the
guest while retaining GPU passthrough:

```text
# /etc/modprobe.d/amdgpu-passthrough.conf
options amdgpu runpm=0
```

The [kernel documentation](https://www.kernel.org/doc/html/v6.10/gpu/amdgpu/module-parameters.html)
describes this option as the control for powering down supported discrete
GPUs when idle. Disabling it trades potential idle-power savings for avoiding
those transitions.

We backed up the guest's module configuration and rebuilt the initramfs for
its active kernel, `6.8.0-151-generic`. Because the GPU had also failed to
initialize after the VM restart, a host reboot was needed to attempt recovery
of its hardware state.

The reboot script checked that no other guest was running, that the cluster
could retain quorum without still-fawn, and that the pool was ONLINE. The
guest shutdown exceeded Proxmox's 90-second timeout, but a follow-up check
confirmed it had stopped. We then rebooted the host without forcing that
second shutdown.

## Checking the recovery at every layer

By 19:02, all four Kubernetes nodes were Ready and all 12 running pods on
still-fawn passed their readiness checks. Inside VM 108:

- The loaded driver reported `runpm=0`.
- `/dev/dri/renderD128` existed again.
- The GPU's runtime state was active and K3s was active.
- The existing GPU recovery hook confirmed successful initialization at
  19:02:25 and cleared its retry counter.

The new boot showed one initial GART initialization at 19:01:03. The earlier
30-second repetition did not return during the initial verification window,
and no new QEMU failure was logged. This was evidence of recovery and an
active mitigation; it was not a long-duration stability test.

## Leaving a repeatable recovery path

The commands are preserved as scripts:

| Script | Purpose |
| --- | --- |
| [Readiness diagnosis](../../scripts/k3s/diagnose-still-fawn-readiness.sh) | Collect node, host, guest, QEMU and GPU evidence |
| [Halted-VM recovery](../../scripts/proxmox/recover-still-fawn-k3s.sh) | Save evidence and restart VM 108 only when it reports `internal-error` |
| [Runtime-power mitigation](../../scripts/proxmox/fix-still-fawn-amdgpu-runtime-pm.sh) | Back up settings, configure the option, guard host reboot and verify recovery |
| [Workload health](../../scripts/proxmox/check-still-fawn-k3s-health.sh) | Show node and pod readiness |

Read-only checks can be repeated independently:

```bash
bash scripts/proxmox/fix-still-fawn-amdgpu-runtime-pm.sh verify
bash scripts/proxmox/check-still-fawn-k3s-health.sh
```

The configuration and reboot modes change the running system and are
separate, explicit steps. The published script also checks actual local
quorum votes, serializes recovery operations, and requires a successful
configuration receipt before rebooting an already-stopped guest.

The [incident record](../incidents/2026-12-04-still-fawn-kvm-amdgpu.md) retains
backup locations and rollback instructions. Those configuration copies are
not VM-data backups. If the fault recurs, the next investigation starts with
the preserved evidence and the confirmed power-management setting rather
than assuming the original cause has been proven.
