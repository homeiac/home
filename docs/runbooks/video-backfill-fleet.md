# Distributed GPS description backfill

The authorized completed-video manifest remains the scope. Daft executes and retries
each stage. The existing PostgreSQL `rough_tasks` / `rough_attempts` tables own work
across hosts through `FOR UPDATE SKIP LOCKED`, attempt leases and atomic saves.
There is no additional scheduler, distributed lock service or result database.

Mac and Piglet run independently supervised Daft workers using their existing
sign-ins. Still-Fawn renders the existing evidence pages through the established
adapter. These host labels identify execution clients, not the remote provider's
hardware. An available GPU alone does not make a host an authenticated model client.
The library workers and their reservations remain unchanged.

Each worker prioritizes ready summaries, then independent chunks, then GPS
preflight/admission. A chunk publication triggers the existing exact-membership
video join. Siblings can run on different hosts; a held request cannot monopolize
the queue. The `general_backfill` kind is an intake handler in the existing queue,
not a new queue implementation. It saves confirmed location skips in PostgreSQL.

The active attempt pointer and sealed stage plans live on persistent worker
storage. Daft retries and service restarts reuse the claim ID and saved provider
reply. A request with an unknown outcome stays held; it is never automatically
reissued. The established per-owner local process lock only protects the local
receipt directory from overlapping service processes. PostgreSQL owns cross-host
claims. Piglet's systemd units reconnect to the persistent pod after replacement;
Mac LaunchAgents survive chat closure but do not establish login-free reboot recovery.

## Repeatable rollout

Use private absolute paths for `DEPLOYMENT` (the original deployment) and `FLEET`
(the new deployment receipts). Plans contain scope identifiers and stay outside Git.

1. Run `verify_backfill_queue.py --plan DEPLOYMENT/adapter-plan.json --output FLEET/queue-verification.json`.
   It tests real concurrent PostgreSQL transactions in disposable schemas and
   verifies exact replay, source fences and atomic saves without calling a model.
2. Run `deploy_backfill_fleet.py --deployment DEPLOYMENT --output FLEET` to stage
   immutable server and worker bundles. This leaves the running baseline intact.
   `--piglet-workers` and `--mac-workers` select additive client counts (default
   four each); these defaults are not a measured maximum or a provider quota.
3. Run `compare_backfill_speed.py --deployment DEPLOYMENT --release FLEET/release/release.json --output FLEET/baseline.json`.
   The default measurement is the preceding five minutes, with exact output
   identities retained privately. Do not replace an unfavorable baseline.
4. Run `migrate_backfill_fleet.py --deployment DEPLOYMENT --release FLEET/release/release.json --output FLEET/migration --apply`.
   It pauses only the old manifest launcher, lets already-started refresh children
   finish, then retires that launcher and admits remaining candidates. Failed and
   ambiguous legacy attempts remain held. Completed results and face repairs stay
   intact. Without `--apply`, it only captures a snapshot.
5. Run `deploy_backfill_fleet.py --deployment DEPLOYMENT --output FLEET --activate`.
   A retained migration receipt is required. This installs distinct native services.
6. Run `check_backfill_fleet.py --fleet FLEET --require-both-backends` to verify
   service state, fresh source-current publications from both hosts, and absence
   of duplicate provider starts. Busy processes alone do not pass.
7. After a full five-minute window following activation, run
   `compare_backfill_speed.py --deployment DEPLOYMENT --release FLEET/release/release.json --baseline FLEET/baseline.json --after-activation FLEET/activated.json --output FLEET/comparison.json`.
   Retain every comparison, including failures. The speed gate requires both more
   whole-video saves and more resolved candidates in the equal-duration window.
   Sequential cohorts can differ in complexity and GPS eligibility; report that
   caveat rather than claiming a controlled causal benchmark.
8. Only after the speed gate passes, install the observer with
   `install_video_backfill_monitor.py --deployment DEPLOYMENT --fleet FLEET/fleet.json --output FLEET/monitor-install.json`.
   Generate the dashboard, commit and merge the Flux change, reconcile, then run
   `verify_video_backfill_dashboard.py --profile PROFILE --require-numeric-eta --output FLEET/grafana-verification`.

All scripts above are in `scripts/photos/rough-vision/`. A failed rollout must be
reconciled from its receipts; do not delete attempts or replay the old manifest
with newly invented claim IDs. The general queue's saved-reply recovery path is
the authority for provider reconciliation.

## Dashboard accounting

[Video GPS and face backfill](https://grafana.app.home.panderosystems.com/d/video-gps-face-backfill)
keeps ETA in the first, top-left card. It combines each source's one verified
whole-video completion or confirmed location skip across all hosts. It never sums
chunks into video counts or averages backend ETAs. Held items remain separate and
do not hide the runnable estimate. The legacy face repair scope stays separate.
Backend lines show actual committed model-client hosts; task leases do not prove
current process occupancy. The observer reads fleet intake facts from PostgreSQL
and old face/skip receipts from their retained volume.

## Incremental summaries for long videos

Stage a release with `deploy_backfill_fleet.py --deployment DEPLOYMENT --output
FLEET --incremental-summaries`. Use a new output directory. The command stages
the matching server and Daft worker bundles. Activation still uses the separate
rollout gate above. Existing releases keep the terminal-only join.

- Start the first draft after completed chunks contribute four distinct sampled
  frames. Count shared frames once. Videos with fewer than four eligible frames
  use their exact available count. The terminal pass can still finish with sparse
  evidence and reports coverage gaps.

- Commit each chunk as it completes. Keep a draft summary bound to the exact
  source version and chunk receipts already considered. Report pending, failed,
  and withheld chunks as coverage gaps until their statuses are known.
- Compare supported claims with the preceding draft and the chunks already
  considered. Exact repeats only advance coverage. Review unfamiliar claims
  together against the prior draft and ask whether they are material. Evidence
  is material when it adds or corrects the video's main
  activity, location, a verified person or their role, or an outcome. Treat a
  substantive contradiction as material. Preserve the exact chunk receipt
  behind each decision. A nearby-place suggestion or anonymous track alone
  cannot establish a location or person.
- Preserve the prose when a review finds the new material already covered.
  Keep one revision in flight per prepared video and combine chunks that finish
  while it runs into the next revision. The join verifies the snapshot before
  admission. Publication verifies the preparation again before committing.
- Key revision attempts to the source binding, prior revision, and considered
  chunk receipts. Reuse the existing PostgreSQL claims and atomic publication
  transaction. Daft can retry the same claim and recover its saved response.
  Mark the video complete only after the terminal join reconciles the exact
  declared chunk membership. Dashboard completion and ETA use that final receipt.

Run `python3 -m unittest discover -s scripts/photos/rough-vision -p 'test_general_s*.py'`
with Daft available and `verify_backfill_queue.py --plan DEPLOYMENT/adapter-plan.json
--output FLEET/incremental-queue-verification.json` before staged qualification.
Test out-of-order chunks, overlapping frames, repeated claims, a late
correction, a withheld chunk, and a source replacement during a draft revision.
The queue test uses disposable PostgreSQL schemas and no model calls.

Compare time to the first usable draft and total synthesis calls in a staged
campaign. The coordinator `read` operation accepts the saved task's run ID
(`general-<task-id>`). Draft results use `linked_generic_video_draft_v1`; the
existing `linked_generic_v1` reader and completed-video metrics receive the final
summary. Verify prose, frame coverage and evidence references against committed
chunk receipts.

### Additive pilot for an approved GPS source

Use the installed coordinator directory of the approved GPS campaign as
`GPS_RELEASE`. Use the transport Python from its existing Piglet worker plan
as `SERVER_PYTHON`.

```sh
umask 077
python3 scripts/photos/rough-vision/rollout_incremental_backfill.py \
  --base "$GPS_RELEASE" --server-python "$SERVER_PYTHON" --output "$PILOT"
python3 scripts/photos/rough-vision/rollout_incremental_backfill.py \
  --base "$GPS_RELEASE" --server-python "$SERVER_PYTHON" --output "$PILOT" --activate
python3 scripts/photos/rough-vision/rollout_incremental_backfill.py \
  --base "$GPS_RELEASE" --server-python "$SERVER_PYTHON" --output "$PILOT" --status
```

Staging selects one approved, source-current GPS candidate and checks for
usable recorded location. Activation fences the old source and task rows in
one transaction, then launches one Daft worker in the existing Piglet
worker pod. The transaction rejects active leases, previous model starts,
and source changes. Keep the private receipt directory for retries. Record
the final publication and its coverage before expanding the rollout. One
completed candidate can verify the path but cannot establish a fleet speedup.

To admit a confirmed multi-chunk location miss, add `--approved-miss
PRIVATE_CANDIDATE.json` when staging and activating a separate pilot. The
private file contains `asset` and `run` from the verified current summary.
Admission checks that the asset is in the original GPS manifest, that the source
and baseline summary still match, and that saved location is absent despite
usable recorded location. It also requires at least two committed child links
and no live summary campaign for that asset. The old publication remains
available until the new final summary commits.

Use the read-only query below to find current two-or-more-chunk summaries in
the original approved GPS manifest that lack a saved location. It checks for
recorded Immich location before reading saved result bodies and reports
aggregate counts. Keep the candidate file private.

```sh
python3 scripts/photos/rough-vision/find_approved_multichunk_gps_misses.py \
  --base "$GPS_RELEASE" --output "$PILOT_CANDIDATES"
jq '.candidates[0] | {asset,run}' "$PILOT_CANDIDATES" > PRIVATE_CANDIDATE.json
```

If a live incremental review was definitively rejected for the legacy
`summary_impact` schema, run
`repair_rejected_incremental_review.py --pilot PILOT --output REPAIR --activate`.
The command checks signed worker receipt digests and the provider's exact
schema rejection before fencing that claim. The corrected attempt uses the
saved chunks and draft. Provider outcomes that cannot be proven remain held.

## Next-available retained-frame clients

Immich v3.4.2 runs recognition serially. Its queue-wide recognition job waits
for thumbnail generation and face detection to finish before per-face work can
advance. If the native queue is blocked and faces are waiting, the optional
recognition admission broker gives already-accepted jobs time to drain. It
delays only requests that can upload a new frame, for up to 60 seconds, and
allows requests through immediately if the queue observation is stale.

Use `rollout_recognition_admission.py trial` to start the candidate broker and
save its JSON output privately. The original broker and the Daft dispatcher keep
running. Use `verify_recognition_admission.py --trial RECEIPT` to compare equal
windows of committed, source-current frames after warmup. If the rate improves,
save the proof and use `rollout_recognition_admission.py promote --proof PROOF`
to carry the measured configuration into the permanent service. For an
unfavorable trial, use `rollout_recognition_admission.py rollback` to send new
calls back to the original broker while accepted calls finish. After either
decision, `rollout_recognition_admission.py retire` removes the trial once its
accepted connections have drained.

To test one extra Immich detection slot, start with
`run_immich_detection_trial.py --preflight`. Run it again with `--seconds 360`
and redirect stdout to a private receipt file. The version-pinned worker uses
Immich's native detection queue and job handler. It stops taking jobs after six
minutes and drains its active job. `measure_immich_detection_trial.py RECEIPT`
checks that three detection jobs ran together and compares equal windows of
source-current committed frames, excluding the first minute of the trial.

`rollout_face_parallel_slice.py start` runs a 20-minute, reversible face
backfill trial when at most ten videos still need frames. It admits one
additional 12-frame batch for each of the two largest currently runnable
videos. The existing source owner prevents concurrent admissions for the same
video. The sibling receives an independent native receipt and range cooldown.
The primary still follows the existing dispatcher policy for source holds.
Save the private rollout receipt and use `verify_face_parallel_slice.py RECEIPT`
to compare committed frames and retained batch outcomes across matched
five-minute windows. `rollout_face_parallel_slice.py stop` restores the existing
entrypoint and lets already admitted work finish.

After a passing trial, `rollout_face_parallel_slice.py promote --trial RECEIPT
--proof PROOF` makes the extra lane available to the largest remaining videos
that fit the configured slot budget. The cohort and source inventory are bound
at promotion. A changed inventory disables additional batches until the rollout
is reviewed. The broker's existing systemd startup order restores the mounted
entrypoint after a restart. Save the production receipt and run the verifier
with `--seconds 180` for a shorter post-cutover comparison. The `stop` command
also removes the startup hook for a promoted rollout.

Run `rollout_face_parallel_slice.py finish` after promotion when only a few
videos remain on an older running dispatcher. Save the receipt privately and
use the same verifier. Rerun `finish` as videos complete or leave cooldown to
redistribute the spare slots without restarting that dispatcher.

New dispatcher releases schedule these batches automatically with the configured
`FACE_CLIENT_SLOTS`. They reserve one slot per unfinished video when capacity
permits, then assign spare slots to runnable videos in disjoint groups of up to
12 frames. A range waiting on Immich has its own cooldown. Other ranges remain
runnable. Once all remaining ranges for a video are cooling, the source wakes
at the earliest range retry. The dispatcher counts in-flight reservations
before assigning more work. The normal release already includes this scheduler.
For the next planned dispatcher release, retire any active compatibility layer
with `rollout_face_parallel_slice.py stop` before changing the release path.

Use `retry_stale_face_backfill_jobs.py` to inspect source-current holds when
Immich's detection queue reports completion without a matching asset marker.
`--apply` requeues up to 12 verified candidates using Immich's native jobs.
It requests preview generation when a candidate has no preview. The next run
can retry detection once the preview exists. A legacy source cooldown can
end early when every pending detection in its batch has a native marker.
The regular dispatcher still verifies face recognition and saves the results.

The existing dispatcher still owns source attempts, saved frame receipts, and
face-recognition completion. Its Daft batch subprocesses can hand bounded
Immich calls to the next available client through a local Unix socket. The
broker queues client calls in memory. PostgreSQL and the existing dispatcher
continue to own durable state.

Use a private output directory for the rollout receipts. Stage the client pod
with `face_capacity_resources.py create --stage client` and verify that it
reaches Immich. Then run `rollout_available_face_clients.py stage` and
`prepare` with `--output RECEIPTS`. Take the first and last baseline snapshots
with `check_face_backfill.py` before running `activate`. The activation mounts
only the entry point for newly started batch subprocesses. Its original bytes
stay on disk, and the dispatcher PID and existing batch processes continue.

After allowing prior in-flight batches to finish, collect two equally spaced
trial snapshots. Run `verify_available_face_clients.py BASE_START BASE_END
TRIAL_START TRIAL_END`. The verification checks matching scope, dispatcher PID,
and slot limit, then confirms unique current-source commits on Fun-Bedbug
from PostgreSQL. Compare total saved frames per minute across all routes.

Promote only after the total rate improves and Fun-Bedbug contributes committed
frames. Provision the permanent Fun-Bedbug bridge through Flux first. Then use
`rollout_available_face_clients.py promote --output RECEIPTS --verification
VERIFICATION.json`. New calls use the promoted broker while open connections
can finish on the trial broker. The promoted exporter supplies the Fun-Bedbug
line to the existing Grafana panel. The ETA continues to use the observed total
rate. If the comparison fails, use `rollback --output RECEIPTS`; leave the
trial broker and pod available for any in-flight calls before cleaning them up.
