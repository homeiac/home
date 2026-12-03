# Still Fawn AMD driver repair

VM108 exposed PCI 1002:67df inside Ubuntu but had no bound GPU driver or DRM
render node. Its running kernel was 6.8.0-136-generic; only extra modules for
kernels 90 and 94 were installed. The matching amdgpu.ko was absent. Firmware,
autoload configuration, Proxmox VFIO binding and passthrough were present.

`prepare-still-amd.py` verifies the existing pinned maintenance image in GHCR
and generates a content-addressed, VM108-only Flux Job. It runs the guarded
`repair-still-amd.sh` inside the guest root. The script checks hostname, VM UUID
and PCI identity, installs the running kernel's extra modules and the generic
image meta-package (which tracks extra modules for future kernel updates), then
loads amdgpu. It does not reboot the VM or reset PCI devices.

The Job limits maintenance CPU use to one core and retains logs, package state,
VAAPI capability output and an encoded test under `/var/lib/still-fawn-amd-repair`.
Success requires actual VAAPI scaling, H.264 encoding and hardware decoding;
`verified` is written only after those commands pass. Failed jobs are retained
without automatic repeated package operations. The existing indexer remains on
the separate Piglet host.

Generate with the repository's mise-managed Python environment and PyYAML:

```sh
python scripts/k3s/gpu-driver/prepare-still-amd.py
bash -n scripts/k3s/gpu-driver/repair-still-amd.sh
kubectl kustomize gitops/clusters/homelab/apps/photo-enrichment/still-amd-maintenance
```

Commit and reconcile through Flux. Read the Job logs and the durable `verified`
receipt before declaring the GPU repaired. Kubernetes application device mounting
and real household codec qualification are separate from this host driver check.
