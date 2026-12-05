# GPS backfill fleet: measured rollout

On December 4, 2026, the authorized GPS backfill moved from Piglet's finite video
loop to four Piglet and four Mac Daft stage workers using the existing PostgreSQL
claims, leases and atomic publication path. Still-Fawn's existing evidence renderer
remained in use. The old launcher's in-flight requests finished before handoff.

## Equal-window result

Both windows are five minutes and use the same fixed backfill profile/manifest.
The baseline ended at 21:27:59 PST; the fleet window ran approximately
21:31:45–21:36:45 PST. Saved output identities and private source receipts were
retained with the deployment; repeated/recovered publications cannot add credit.

| Native unit | Piglet baseline | Fleet | Change |
| --- | ---: | ---: | ---: |
| Whole-video saves | 7 / 5 min (1.4/min) | 11 / 5 min (2.2/min) | +57% |
| Chunk saves | 6 / 5 min (1.2/min) | 11 / 5 min (2.2/min) | +83% |
| Resolved candidates: verified summary or confirmed GPS skip | 123 / 5 min (24.6/min) | 157 / 5 min (31.4/min) | +28% |

These are measured sequential production windows, not a randomized benchmark.
Video complexity and GPS eligibility can differ between them. The result supports
the rollout's speed gate; it does not establish a maximum worker count or promise
the same ratio for the remaining videos.

At the readback, fresh publications were 10 summaries and 10 chunks from Mac,
and one summary and one chunk from Piglet. PostgreSQL recorded zero duplicate
provider starts. All eight native services were running. The existing household
index and rough services retained their original PIDs and zero restarts.

## Verification and operating limits

- 44 focused schema, GPS-context, accounting and dashboard-layout tests passed.
- A real Daft retry test preserved the same sealed claim ID after a compute error
  and resumed an existing active attempt.
- 16 real PostgreSQL tests passed in disposable schemas, covering concurrent
  ownership, lost acknowledgements, exact replay, atomic save rollback, source
  fencing and independent work continuing beside an ambiguous request. They made
  zero model calls and modified no production rows.
- The migration's first admission transport timed out after 30 seconds. Resuming
  with the retained drain receipt and the same deterministic task IDs completed
  admission; no model request was repeated. The repeatable script now supports it.
- Piglet uses systemd supervision. Mac uses LaunchAgents; unattended reboot without
  login has not been qualified. No shared host was rebooted for this rollout.
- Two legacy review candidates remain separate; they were not blindly resubmitted.

The saved-results graph briefly lagged PostgreSQL (70 shown versus 75 saved at
the check). Piglet's line was also mostly flat while it resolved GPS preflights
and Mac claimed descriptions. The new graph adds a globally deduplicated combined
total beside the backend lines. The observer now includes PostgreSQL preflight
receipts in the combined ETA, always in the top-left card. Grafana deployment
was initiated only after the speed comparison passed.

Runtime implementation: [PR #478](https://github.com/homeiac/home/pull/478).
Grafana change: [PR #480](https://github.com/homeiac/home/pull/480).
Repeatable procedure: [backfill fleet runbook](../runbooks/video-backfill-fleet.md).
