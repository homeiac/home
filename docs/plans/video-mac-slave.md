# Optional Mac video executor

User requirement: use available Mac compute without moving queue ownership,
indexing, recovery or the other workers back to the Mac.

The existing Still native owner remains the only claim/acceptance authority.
Mac pulls immutable requests, retains one source copy per content hash, runs
independent single-threaded model processes and returns their exact inventories.
Scheduling journals and accepted outputs live on Still. Mac disappearance offers
zero new slots; it is not evidence that old processes were reaped. Interrupted
work requires positive cleanup before another attempt. Server source, fleet,
adopter and index services are independent of the optional Mac worker.

Acceptance requires real server-issued household chunks, matching returned
inventories and native accepted chunk rows, concurrent worker observations and
server progress while the optional worker is disconnected. Installation or a
generated qualification does not meet household throughput acceptance.

Baseline at 2026-12-02: Mac has 18 logical CPUs and 48 GiB RAM; its old queue-owned
consumer is disabled. Still prepared two new sources after scoped recovery,
with 151 completed chunks and ten active claims at epoch 1796229762.087185.
An active claim is not proof that its model process is running. No Mac throughput
or completed-78 claim is made by this plan.

Dispatch repair: the Linux controller must accept kernel process group zero
when proving that a specific positive process group has exited. The old check
left 18 finished no-source enrollment checks stuck pending. The installed fix
reconciled all 18 without issuing claims. Native request deadlines and explicit
revocation govern execution; there is no additional 30-second worker cutoff or
one-hour source-transfer timeout. Poll offers are consumed once, so a retained
heartbeat cannot grant more slots after disconnect.

An idle-only upgrade preserves the scheduler journal and verifies every old
enrollment exited without a claim before changing its service selection.
Eleven adapter boundary tests pass. Generated model qualification remains
separate from household work; the first post-fix check still had zero Mac
model jobs because no unclaimed prepared source was available.

The optional Mac admission loop now yields new whole-source claims while the
server dispatcher has fresh observed free capacity. Existing Mac parents keep
running, renewing and publishing. This avoids the faster Mac polling loop taking
every newly prepared source before Piglet can use it. Missing/stale server status
does not suppress the optional worker; the existing native retry interval defines
that observation budget. `upgrade_server.py` changes only the assignment-loop
service selection, preserving its config, journal, worker endpoints and model PIDs.
# Direct original transfer

`enable_direct_source.py` switches only a positively idle Mac executor. Its media
connection goes directly to the inventory-bound Pumped-piglet host and discovers
the source library from the existing native service. Still-fawn supplies only a
persistent authorization channel. Each range is authorized against the current
parent and plan; the source file identity is checked before and after transfer,
and the Mac verifies the whole content hash before promoting its local cache.
Existing completed chunk receipts and model/runtime profiles are preserved.

This removes Still-fawn from the Mac's original-video byte path. It does **not**
move the canonical queue, index, result uploads, or preparation authority off
Still-fawn. Those remain an explicit migration dependency after the degraded
ZFS mirror was observed on 2026-12-02. Do not call the entire system independent
of Still-fawn storage based on this worker change.

`server-dispatch/pause_disk_writers.py` records the degraded-host hold in
`/etc/household-video/disk-writers-paused` and installs systemd start conditions
for source preparation, its recovery timer/service, and indexing. It requests
their normal graceful stop; it never signals remote model units. The index
installer respects this hold before scanning its libraries. Removing the hold
is not a repair for the failed SSD; migrate storage or repair it first.

