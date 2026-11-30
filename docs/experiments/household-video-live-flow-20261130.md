# Household video live pipeline: rendered acceptance

Work item #250; 2026-11-30. Presentation owner: video dashboard chat;
native schema/installation and workload actuation: video implementation owner;
independent scoped review: manager and Knowledge Index. Reporting changes add no
canonical store and do not mutate the operational queue or resource policy.

## Outcome and deployed artifact

The [live pipeline](https://grafana.app.home.panderosystems.com/d/household-video-flow)
shows Library → local preparation → local runnable chunks → Mac, plus a separate
remote preparation/cache route feeding remote compute groups, then publication
and saved evidence. Physical still-fawn and VM108 are distinct. Static arrows show
routes; real values refresh every 15 seconds. This is not simulated packet motion.

Final served version 5 exactly matches merge `5098f77853d9b66d9f0a355147e8edfe530bb23b`
and source `f46309b610c4868c8cc24b84b7d33e274251fcd8`. UID, title, panels,
refresh and allowed intervals were independently read from provisioned Grafana;
Flux applied that exact revision. Existing overview geometry is unchanged, with
prominent flow links rather than another oversized main-dashboard ConfigMap.

## Findings and corrections

Actual browser verification caught defects absent from source-only checks:

- Version 1 had refresh disabled because 15 seconds was not allowed, abbreviated
  counts, unlabeled Unknown values and clipping. PR #341 corrected these plus a
  phase-vector precedence error. Nine real Promtool cases include fresh Working,
  ambiguous-phase Unknown and stale/mixed-reporter counterexamples.
- Version 2 still wrapped two labels. PR #342 corrected their text/placement.
- Native Canvas connections retained old pixel endpoints after sidebar resize.
  PR #343 replaced that layer with the same static graph in a percentage-scaled
  SVG background. Version 4 failed visibly: Grafana prefixed the data URI with
  `public/`. This failed render is retained, not counted as acceptance.
- PR #344 supplies a local URI fragment satisfying Grafana 12's resource resolver.
  The exact embedded SVG decoded in Chrome before deployment. Version 5 rendered
  all arrows correctly and kept endpoints aligned through sidebar open/close and
  viewport shrink/restore. No script, external asset or new plugin/service exists.

Chrome verified exact counts, persistent labels, actual Working/Input wait/Idle
phases and automatic refresh without manual requests; sequential observations
included saved counts 1,049 → 1,050 → 1,052. These are distinct observation cutoffs,
not a controlled throughput experiment. All six groups and footer fit the default
1512px desktop view. At 1366px with an open sidebar some fixed labels wrap; narrow
screen readability is not qualified even though route alignment survives.

## Validation and evidence attribution

- At `dcdfd752`: 136 tests and 18 subtests passed, including pinned Grafana 12
  frontend transformations. The final resource delta passed six Canvas checks.
- Nine real Promtool cases passed; temporary synthetic test storage was removed by
  Promtool. No production series or service configuration was changed.
- Final query formulas were unchanged by route corrections. The live expression
  check covered 57 expressions with zero invalid. Final single-cutoff readback
  captured all 44 Canvas fields, retaining explicit Unknowns.
- Manager exact-head reviews are scoped static reviews, not blanket test or
  producer-quality certification. Normal Claude/offline CI passed. Entire's
  agent did not run because organization credits were exhausted; no pass claimed.

Private durable evidence set `live-flow-verified-v5` contains 17 hashed entries,
including initial/failed/final screenshots, provisioned JSON, live field values
and sequential native projection. Directory/file modes are 0700/0600; no private
media or credentials are committed here. Manifest SHA256:
`e02671ff8067646a20776ad0455278c9eb58038181343eea0460731c4a8f1753`.
Receipt SHA256:
`8cd12dbfa15a4fdf53f4a5d0e607444ce1a88153d1a9be64e4147cd48d9ea637`.

## Open facts, not fabricated activity

Source byte/window rate, whole-source readiness without its own native clock,
remote current occupancy, publisher pending count and qualified Tempo delivery
remain Unknown when absent/stale. Producer heartbeat cannot revive older ready
counts. Local runnable chunks are not whole-source coverage; a partial remote
copy is not whole-ready; prior accepted output does not prove a process is alive.
Private evidence saves are not reviewed highlights or canonical publication.

V owns subsequent native provider qualification and normal reporter installation;
F owns remote observations. Presentation delivered useful access without gating
ongoing extraction on telemetry completeness. No workload service restart, model
request, allocation change or producer write occurred in this visual follow-up.
