# Cricket/video operational dashboard verification

Date: 2026-11-29 (America/Los_Angeles). Refs #250.

The missing Cricket/video section is now published in the existing Knowledge Index
Grafana dashboard, under **Video processing · Cricket and household temporal evidence**.
It uses the requested six summary cards and two backend charts, followed by scope,
worker, freshness, retained-evidence and queue-state detail. Existing panel IDs
1–300 were preserved; the new section uses 301–315. The executive overview from
PR #315 remains above the workload sections.

[Open Knowledge Index](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?orgId=1&from=now-1h&to=now&refresh=30s).
[Open the completion card directly](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?orgId=1&viewPanel=panel-302).

## Source, deployment and actual readback

- [PR #313](https://github.com/homeiac/home/pull/313), merged `d3162f8`, makes the
  dashboard requirement explicit for every workload in the playbook and skill.
- [PR #314](https://github.com/homeiac/home/pull/314), merged `f8980c0`, adds the
  source-bound exporter, dashboard, layout test and independent readback tool.
- [PR #316](https://github.com/homeiac/home/pull/316), merged `5887db6`, resolves
  stale occupancy and evidence-binding findings; exact reviewed head `1b95a15b`.
- Flux source and `photo-enrichment-preview` Kustomization independently returned
  `Ready=True` at `master@sha1:5887db6eb1f464d2fa82d6def222ddb2ae525166`.
- Independent Grafana API readback returned provisioned dashboard **version 92**.
  All **15 video panels matched source exactly** and all **23 datasource queries
  succeeded**. One rolling-rate query had insufficient history, explicitly distinct
  from the named closed diagnostic average and elapsed trial average.
- Five current-occupancy expressions returned no series when the existing TSDB
  samples were evaluated 120 seconds later. This is an expiry-control probe, not
  an observation of future workload execution.
- Independent browser inspection verified the six-card/two-chart rendering,
  readable single household ETA state, stage labels, actual values and preserved
  executive/workload sections. No dashboard edits were made through the browser.

The implementation chat owns the separate 15-second aggregate reporter. Its
reported installed release is `f36e8b3a7a80e7b8`; the household backend counter is
retained in source commit `0c62eec` (equivalent reporting delta from `be41ce16`).
This receipt independently checks its aggregate output, not the installation
mechanism or an inference-quality claim. Credentials stay inside the existing
Grafana sidecar; private source identifiers are not metric labels.

## Reconciled scopes at the verification cutoff

Served-value cutoff: **2026-11-29 18:14:04 PST** (2026-11-30 02:14:04 UTC).

The served values were independently compared with a fresh read-only native queue
and receipt aggregate. The snapshot reconciles exactly:

| Stage / unit | Saved or reused | Remaining / blocked | Failed or withheld | Meaning |
| --- | ---: | ---: | ---: | --- |
| Household temporal evidence / videos | 15: 10 new + 5 reused | 4,466 source-blocked | 2 metadata-withheld | Total 4,483 registered videos; approximately 0.3% saved/reused, not full-library semantic completion |
| Closed joint diagnostic / videos | 5 new | 0 | 0 | Closed five-video diagnostic; not five additional unique videos to add to household progress |
| Cached joint trial / partitions | 3 complete | 0 running | 1 stopped/failed | Four-partition retry, not four new source videos; initial ten requested contexts remain historical |
| Retained person stage / partitions | 4 | Separate artifact count | Separate artifact count | Saved person partitions are not completed joints or confirmed highlights |

Backend totals show household **10 new**, diagnostic **5 new**, and cached joint
trial **3 new** in distinct stage series; reuse does not inflate those totals.
The cached trial is closed with zero alive/CPU-advancing workers in its current
receipt. These values must not be used to assert the state of a later trial.
The original pressure-triggered stop is history, not a qualifying capacity failure.

No representative sustained household rate is established. The fleet ETA therefore
reads **Unavailable**. Closed-run averages are named references, not fleet ETA or
rolling production rates. Frames/person observations/poses remain separately labeled
retained evidence. No reviewed four/six/wicket or canonical OpenLABEL publication
completion is claimed.

## Checks, failures and evidence

- Seven focused reporting/layout tests passed after the freshness and binding fixes.
- Existing metrics/dashboard regression passed **44/44**. Its first sandboxed run
  failed four local HTTP-stub assertions because binding a loopback socket was
  denied; the permitted rerun passed. No production service was involved.
- Final pre-integration live query validation passed **408 expressions, zero
  invalid**. PR #315's executive integration has its own verification; the final
  exact video-panel API readback above uses the combined served dashboard.
- Independent static reviews closed the stale-open receipt, exporter-age and
  detailed queue-state findings. The display withholds current occupancy after
  90 seconds without an exporter report; unknown is not converted into zero.
- GitHub Claude review passed for the dashboard and freshness PRs. Entire did not
  supply a passing agent review; local hooks were unavailable/skipped and external
  gates remained unsuccessful. No Entire pass is claimed.

Private timestamped API/query values, native aggregate snapshots and validation
logs are retained outside Git with a hashed evidence manifest. The reusable
`scripts/knowledge-index/video_observability/verify_dashboard.py` binds expected
panel definitions to the served revision, executes the actual datasource queries
and records freshness probes without exporting Grafana credentials.

This closes dashboard reporting and live verification for these observed stages.
It does not close source-route scale, semantic quality, human review, native face
coverage, canonical publication, whole-library completion or capacity tuning.
