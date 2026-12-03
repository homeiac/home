# Control-plane contention recovery

2026-12-02: K3s controller leadership loss followed etcd ReadIndex timeouts. All four server APIs intermittently failed readiness. Guest/host CPU and I/O contention were measured; no OOM, datastore corruption or NOSPACE alarm was found. Do not reset etcd data or membership for this symptom.

Applied changes:

- PR382 moves the Daft Ray head off the single-vCPU Fun member onto PVE.
- PR383 preserves live CPU-share protection. Piglet is service-only within VM105; the independent Proxmox-host video indexer is outside that scope. The host qemu.slice change requires that VM105 is its sole member. No CPU quotas or service restarts are added by those scripts.
- `export-metrics.py` uses one DuckDB query thread. The read-only exporter had consumed approximately four CPU cores. `reduce-metrics-contention.py` applies the exact guarded patch with a backup and restarts only the exporter; it verifies the video index process is unchanged.

Validation: authenticated etcd health passed all four members at 45–64ms, no alarms, term2507; all four authenticated Kubernetes readyz checks passed repeatedly after the exporter repair. The video indexer retained PID648101 and continued advancing. These are incident observations, not a permanent capacity guarantee.

`check-api-readiness.py` checks all inventoried endpoints using existing TLS trust/auth. `check-etcd-endpoints.py` runs within a control-plane guest and uses checksum-verified official etcdctl plus local certificate paths; credentials remain inside the guest. It reads status, health and alarms only.

Backups/receipts are in `/var/lib/k3s-control-plane-repair` on the affected host/guest. CPU shares can be restored to the recorded original weight; an unset weight uses systemd's default100. Restore the exporter from its digest-named backup only if the query-parallelism repair must be reverted. The unrelated 120-second caption-polling quota experiment auto-restores infinity via a server-owned timer and is not a permanent limit.

A single nonleader Fun K3s restart was performed after four-member authenticated quorum health passed to clear a failed startup hook. No member was removed, no data reset occurred, and no leadership transfer was performed (Still-fawn was already the requested leader). Piglet's first guarded attempts did not reach the guest because QGA was unavailable. A later guarded retry at epoch1796275047 did restart only VM105 K3s after freshly verifying the other three members healthy and Piglet not leader. The intent's human-readable quorum label retained an older term/leader string; the executed guard is authoritative, so do not reuse that label as current evidence.
