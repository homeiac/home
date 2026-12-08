# Household video coordinator relocation

The coordinator, canonical queue, preparation cache, returned evidence and index
run on `pumped-piglet.maas`, on dedicated `local-2TB-zfs` NVMe datasets. The Mac is
an optional executor. Its original-media connection and coordinator connection
both go directly to Piglet. Still-fawn is not a media relay or a new-work target.

Inventory addresses come from `proxmox/inventory.txt`. Existing verified public
host keys are retained for both hostname and inventory-IP lookups. No private
keys, authentication contents or live job evidence belong in Git.

## Operator commands

Run these scripts from this checkout using `mise exec python@3.11.15 -- python`:

1. `check_migration.py` verifies source selections and destination storage.
2. `start_stage.py` starts a Piglet-owned systemd copy. It does not copy the live
   canonical SQLite database or activate another writer.
3. `start_handoff.py` installs pinned scripts, pauses an idle optional Mac poller,
   and starts the Piglet-owned handoff. It waits for staging, gracefully closes
   source controllers, verifies old operation exits and process-group absence,
   creates a checked SQLite backup, copies the closed delta, then activates.
4. `resume_mac.py` reconnects the preserved executor only after Piglet activation.
5. `check_live.py`, `check_transports.py` and `status.py` provide bounded readback.

Do not rerun activation against an active destination. `resume_activation.py` is
for a preserved, failed preflight with a verified old-host stop fence. It rejects
unrelated configuration drift and active destination writers.

After relocation, `clean_migrated_mac_payloads.py` audits retired Mac staging
files. On the Mac, start with `--group remote-dispatch --server-first
--minimum-kib 512 --limit-mib 2048 --receipt /private/tmp/mac-payload-audit.jsonl`.
Use `--apply` with a fresh receipt path to reclaim the verified files. The
command requires the Mac retirement marker and Piglet activation marker and
compares the size and SHA-256 of each file against the copy at the same path on
Piglet. Keep the receipt local. The command leaves databases, job receipts and
files without a matching copy in place.

The source `/etc/household-video/coordinator-relocated` condition prevents its
services from restarting after transfer. Source model processes are never sent
signals. Existing claims and completed chunks transfer unchanged. The destination
`RELOCATED_ACTIVE` marker gates the GitOps index and source-recovery installers.

Still-fawn's new dispatch is disabled separately from the scheduler's original
claim policy. Reclaimed slots cannot accidentally refill that backend. Existing
children remain observable. Piglet uses local Proxmox control for VM105, avoiding
a self-SSH observer being mistaken for an old writer. Remote backends still use
their inventory-bound SSH paths and existing execution profiles.

## Preserved recovery evidence

The December 2 transfer preserved 3,979 completed videos, 5 reused, 68 running
and 431 withheld at the queue handoff. These are dispositions, not concurrent
worker counts. They do not establish that the previously requested remaining
videos or all indexing are finished.

The first activation failed on a cross-filesystem archive rename, before starting
destination services. A later preflight rejected a changed scheduler policy
binding; dispatch disablement was moved outside that policy. Both failed releases
and logs remain under `/root/household-video-relocation` on Piglet.

Three old Piglet cache attempts had failed at Target construction before remote
initialization. Their exact exit receipts and original folders were archived;
only their derived cache holds were removed. Other failed jobs remain held.

`select_local_transport.py` supports the later same-host route correction. It
uses a normal dispatcher stop, exact local exit and remote writer proof, and
requires the failed cache to remain registered and remotely uninitialized.
`recover_cache_initialization.py` is a separate, guarded completion of an
interrupted empty initialization. Neither operation resets canonical claims or
starts a model. Receipts distinguish zero-action runs from actual recovery.

## Verification

The focused unittest suite covers missing/mismatched exit receipts, live groups,
reclaimed-slot disablement, scoped failure retirement, and the exact privileged
physical-host local-route predicate. Native checks and actual jobs remain the
deployment acceptance evidence. Index `held` entries are not reported as indexed.

## MPEG pixel-aspect correction

The first real Piglet chunks exposed a decoder rejection of valid MPEG-2 8:9
sample aspect ratio. `display_geometry.py` calculates square-pixel output from
the positive rational source ratio (720×480 becomes 640×480) and preserves the
invertible encoded-pixel coordinate mapping. Unknown ratios and unsupported
reflection/shear remain errors; existing square-pixel output stays identical.

`prepare_geometry.py BACKEND` stages an immutable worker module tree on the
selected backend, runs six tests there including a generated MPEG decode, and verifies that the execution
profile changes only the geometry module hash. It does not select the runtime.
`select_geometry.py` uses a Piglet-owned systemd operation to stop only the
dispatcher gracefully, verify exact failed local and remote operations, retain
failure receipts, and invoke the existing owner CAS to retire those attempts.
Only the proved geometry failures with no return are eligible. The original
cache, other backend work, parent claims, access policy and model files remain.
New attempts receive the new profile; old requests are never rewritten.

Use `check_geometry.py --qualification` for qualification/selection receipts and
`check_real_chunks.py` for request-bound native units and phase progress. A
successful installation is not proof of completed household work.

`check_real_chunks.py --canonical-only` reads request-bound acceptance and local
return extents without querying VM105 during an active guest-agent transfer.
The December 2 correction produced two newly accepted household chunks, then
the native coordinator issued the next two automatically. Each accepted chunk
has its original request and return digest in the Piglet-local canonical queue.
This is chunk completion, not whole-video or backlog completion. Still-fawn's
media-writing services remained inactive, and the other four Piglet services
retained their PIDs during the decoder correction.

The follow-up CPU qualification covers Chief, Fun CT112 and PVE VM107. An MJPEG
stream with no pixel-aspect field uses its encoded pixel grid and records that
basis explicitly; it does not invent a reported source ratio. Missing H264
ratios and unsupported display transforms still fail. Each backend's selected
model profile changes only the geometry hash. Other backend selections and the
disabled Still-fawn route are preserved during sequential handoffs.

Chief subsequently completed a previously blocked household video, and Fun ran
two real person-detection chunks. The first PVE selection encountered a fresh
metadata startup timeout, restored dispatch and retained the failure; an
unchanged retry selected successfully. Selection alone is not PVE work credit.
`check_real_chunks.py --backend BACKEND` prioritizes outstanding attempts over
historical completions. `check_remaining.py` reports current queue and holds
without treating `no_interval` or pending records as live workers.

## Historical evidence and index recovery

`check_archive.py` reads the canonical held descriptors on Piglet, then inventories
their pinned dependencies on the Mac. This includes actual sampled frame JPEGs,
not just manifests. `copy_archive.py` performs a finite, non-overwriting transfer
of those immutable files to Piglet and starts server-owned verification. It does
not copy a live queue or grant new source access.

`restore_archive.py` verifies the inventory digest, every file digest and path,
then requeues only the matching `FileNotFoundError` index holds in short native
transactions. The existing index owner still performs its normal fresh source
checks. Accepted timestamps, jobs and claims remain unchanged; this is recovery
of historical indexing, not new video completion. The Mac can disconnect after
the file transfer finishes. `check_archive_copy.py` reports transfer and verifier
state. `start_archive_restore.py` can run a corrected immutable verifier only
after the original verifier has exited.

`check_host_pressure.py` reads native CPU, memory, disk, network and pressure
counters. `deprioritize_archive.py` changes I/O priority only for the exact
PID/start-bound archival rsync receivers. It does not throttle model workers.

An in-flight cache keeps its originally registered runtime when a decoder-only
upgrade changes geometry code, module placement and its qualification receipt.
Other runtime changes remain rejected. New model requests always use the selected
decoder profile. `test_cache_geometry.py` exercises both continuation and rejection.

December 2 archive verification completed for 288,731 files (17,216,041,521
bytes), and requeued 2,734 exact missing-file holds. `check_index_restore.py`
verifies the current immutable revision, its exposed alias, a restored partition,
and an actual digest-bound frame. The transfer is finished; ongoing indexing
uses Piglet-local files.

`recover_legacy_claims.py` checks only migrated Chief attempts with positive
failed-runtime evidence, fresh source authority, no returned output, no live
remote group and no competing source writer. Its short native transaction
rechecks exact claim/version/generation and preserves accepted work and other
claims. `start_legacy_recovery.py` runs this as a finite Piglet-owned job;
`--apply` enables only those proven releases. The first application released
16 old failed claims and retained four insufficiently evidenced cases.

The optional Mac dispatcher accepts fresh capacity independently of server free
slots. Its `DRAIN` suppresses both new offers and recycled slots while existing
results reconcile. `mac-slave/prepare_geometry.py` qualifies only the geometry
module; `select_geometry.py` requires fresh idle observations, positive process
cleanup and reconciled results before changing the execution profile. All old
requests and accepted chunks retain their original profiles. A failed handoff
leaves DRAIN in place, never dispatching mismatched profiles. `check_upgrade.py`
reports the exact remaining drain records.

## Knowledge Index executive summary

`executive_metrics.py` reads the relocated canonical queue in read-only SQL and
existing dispatcher journals. `install_executive_metrics.py` installs its
immutable release and 30-second oneshot timer on Piglet, writing into the existing
node-exporter textfile directory. It performs no worker/network probes, media
reads or claim mutations, and changes no processing service. SQL failures publish
availability zero without replacing missing counts with zero.

The executive dashboard pins these metrics to Piglet and expires counts after
90 seconds. Completed/reused videos, unfinished claims, withheld metadata and
index outbox states are distinct. Index outbox counts exclude pre-existing
baseline partitions. Backend dispatch status comes from each coordinator's own
clock and is explicitly not model-process occupancy. Original native acceptance
timestamps determine the 15-minute video rate; restored index entries never add
video throughput. The old Mac-era collector remains untouched for other views.
