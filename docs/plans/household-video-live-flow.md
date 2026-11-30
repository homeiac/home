# Household video live pipeline flow

Registered: 2026-11-30 13:06 Pacific. Work item: #250.
Owner: video dashboard presentation chat; producer metrics: video implementation
owner; independent challenger/readback: Knowledge Index; shared guidance: manager.
This is the authorized visual reporting follow-up, not a new execution route.

## SMART outcome register

| ID | Required user-visible outcome | Measurable acceptance | Deadline / method |
| --- | --- | --- | --- |
| VF01 | Recognizable left-to-right Library → Prepare/copy → Runnable ready buffer → real-node compute groups → Publication/saved | One built-in Grafana visual panel, arrows, visible buffer fill/empty state and actual node groups; a table or extra stat cards alone fails | Source-tested candidate by 13:40 Pacific; deployed/rendered acceptance target 14:30 Pacific on Nov 30 |
| VF02 | Show where work waits without inventing activity | Bind native stage counts/state/wait reasons and observed occupancy; measured source bytes/ready/useful rates; independent timestamps; unknown/stale visibly different from measured zero; claims separate from processes | Deterministic binding and stale/missing/zero tests, native-to-served readback before closure |
| VF04 | Read-only native snapshot projection needed for the visual | Map only existing source/consumer snapshots to frozen flow metrics, with generation/freshness/unit fixtures; no producer writes/new observer/service | Added prospectively at 13:16 Pacific; V retains schema and normal installation; same live target |
| VF03 | Drill into real stage delays while preserving existing overview | OTel links use existing trace source/known query fields; original six-card/two-chart geometry retained; no illustrative animation or scenario controls shown as live | Exact generated/served checks and actual Chrome screenshot comparison to user reference before closure |

Relevant: make the existing distributed household pipeline understandable without
interrupting its preparation, extraction or publication services. Achievable using
the served Grafana 12 built-in visual panels and existing native metrics; missing
provider facts must display unavailable with an owned gap, never guessed counts.
Time-bound targets are reporting targets, not worker leases or new production caps.
If a native provider is absent, deliver the flow with explicit unknown rather than
stop production or fabricate a state; record owner and follow-through.

Reference: `work/visualizations/input-supply/input-supply.html` supplied by user,
plus the user's illustrated-flow screenshot. Its packet animation and what-if
controls are illustrative and are intentionally not copied as live measurements.
No private source identity, media or credential is to enter Grafana labels or Git.

## Bounded implementation and verification plan

1. Confirm one generator owner; inspect the current native reporter and Grafana
   built-in visual schema. Compare Canvas and NodeGraph against fixed left-to-right
   recognizability, metric bindings and unknown behavior. Record independent
   research/challenger feedback before choosing the concrete panel.
2. Freeze a small metric-to-element contract with the producer owner. Reuse
   authoritative native state and existing OTel, preserving per-node/phase clocks.
   The producer owns any narrowly needed metric additions and their deployment.
3. Add a deterministic generator module and tests for topology, measured bindings,
   freshness/unknown/zero semantics, source scope, no synthetic occupancy, links,
   and preservation of the original overview. Do not edit reporter/runtime here.
4. Review an isolated latest-master PR; merge through normal GitOps after checks.
   Independently read served revision/queries, render the actual flow and compare
   it to the reference, retaining aggregate receipts and a screenshot.

## Open dependencies and claim boundaries

- Native per-node alive compute observations may not exist for every executor.
  Owner: video implementation. Need current generation/PID-start-bound native
  observations; prior backend completions are not current occupancy.
- Publisher and preparation subphase counters/rates need exact producer semantics
  and clocks. Owner: video implementation; reuse available fields first.
- Built-in Canvas/NodeGraph support must be verified from served Grafana 12 source
  and actual rendering. Owner: presentation; no plugin/service installation.
- Source-check/copy delays need actual OTel trace evidence. Owner: producer; do not
  infer a hardware bottleneck from idle workers or configured bandwidth alone.
- This work adds no canonical store, model inference, resource allocation, service
  restart, STOP marker, source policy or queue mutation. Existing PostgreSQL/
  OpenLABEL, private operational SQLite and immutable proof boundaries remain.

## Progress

- [x] Register outcomes and coordinate producer/presentation/reviewer ownership.
- [x] Choose built-in Canvas after official-source research and independent
  manager challenge; fixed percentage geometry and static route arrows.
- [x] Bind available native producer metrics and deterministic counterexamples;
  absent providers remain explicit owned gaps below.
- [x] Review/merge/deploy and verify actual served flow against reference.
- [ ] Qualify currently absent native rate/remote activity providers and real
  Tempo delivery; these are producer follow-ups, not a reporting completion claim.

## Research and bounded decision record

The required outcome researcher inspected official Grafana 12.0.0/12.0.1 Canvas
schema, element runtime and connection examples. Canvas provides fixed topology
and static arrows; NodeGraph remains a fallback but automatic layout weakens the
requested visual resemblance. Canvas root does not auto-fit a logical viewBox:
element percentage-edge constraints will express the layout, with independently
legible fixed fonts. Instant time-series aliases bind metric-value elements.
Missing fields need a presentation-only -1 sentinel mapped to Unknown so the
renderer cannot leave a misleading Field not found label; the sentinel never
enters arithmetic or producer metrics.

The current Knowledge Index decoded ConfigMap is 983,650 bytes. A separate,
prominently linked native Canvas dashboard using the existing sidecar/GitOps path
is the preferred size-safe deployment if an appended panel exceeds one MiB.
No new service or plugin is introduced. Independent KI challenge is requested.

Manager counterexample accepted: ready=0 with busy compute is not starvation.
Only fresh explicit input-wait/available-capacity evidence plus eligible backlog
may support an input-starvation claim. The first visual can instead report native
state directly; it must not subtract generic alive from configured counts.

Read-only projection ownership clarified prospectively: this chat may implement
only snapshot-to-metric reporting; V owns field semantics, native installation,
all producers and all workload actuation. No new process sampler is implied.

## First implemented candidate

Source worktree: `.worktrees/video-live-flow`, branch `codex/video-live-flow`.
A separate generated Canvas ConfigMap avoids exceeding the current dashboard's
size limit. Local source preparation → local runnable chunks → Mac is separate
from remote preparation → node-local caches → remote compute. The physical
still-fawn host route is distinct from VM108 and shows unknown activity until
native evidence arrives. A partial copied prefix never fills a whole-ready cache.

The read-only adapter uses current owner-bound serial phase/clock, explicit native
`slot_supply.runnable_chunks` (own clock preferred), strict local alive flags and
separate publisher clock/flags. Whole-source candidate readiness requires the
new role/schema and is unknown before native deployment; held/claimed rows cannot
supply runnable counts. Remote activity, real source byte/window rate and ready
arrival rate remain unobserved unless the native provider exists. They are not
replaced with configured capacity or lifetime charged bytes.

V confirms current video OTel is standard SDK batching to a private local journal,
service name `cricket-indexer`; Tempo delivery is not independently established.
The first visual therefore exposes this tracing gap rather than inventing a
clickable ingested trace. V owns collector qualification and real byte-window and
ready-source providers, without a production gate. F owns remote native process
observations; they were requested through authorized coordination.

Mixed-reporter counterexample addressed: values are filtered by their matching
`job,instance,scope,stage,component,node` clocks and availability **before** display
aggregation. A fresh zero from one reporter cannot revive another's stale nine.
The initial Promtool fixture run failed because the existing container's `/tmp`
is read-only; the rerun used only Promtool's automatically cleaned synthetic test
storage on its existing writable volume, with no production-series/service writes.
Seven real Promtool cases passed, including stale/missing/held/busy-empty cases.

Validation checkpoint before PR: 134 tests and 18 subtests passed, including the
pinned Grafana 12 frontend transformation engine (zero skips). Seven real
Promtool snapshot/freshness cases passed. Initial combined live expression check
validated 702 expressions with zero invalid; the final topology is rechecked
separately before merge. No deployed/rendered acceptance is claimed yet.

## Actual-render correction

Initial PR #340 deployed through Flux as `ad6d2112`; the first real Chrome
screenshot exposed acceptance defects that source validation had missed:
15-second refresh was absent from the allowed intervals, count formatting hid
increments as 4 K / 1 K, and mapped Unknown values lost their suffix labels.
The follow-up adds explicit allowed refresh, exact locale counts and persistent
phase/process/rate labels; the compact panel height is a rendering candidate,
not a claim of full viewport fit until the next actual screenshot.

A separate query correction parenthesizes the phase vector before its uniqueness
comparison. Real Promtool fixtures now cover fresh Working and conflicting-phase
Unknown, alongside the earlier seven cases. The whole-source readiness correction
requires its own `ready_observed` clock; producer heartbeat cannot refresh an older
readiness snapshot. V installed that read-only correction separately, without
changing source/consumer services. Before publication, 136 tests and 18 subtests
passed; all nine real Promtool cases passed. Final rendered acceptance is pending.


## Live presentation acceptance

PRs #340–#344 are merged. Final Grafana version 5 matches merge `5098f778`
and source `f46309b6`; 15-second refresh, exact counts, persistent labels,
actual phases, all six node groups and static routes were verified in Chrome.
Sidebar and viewport roundtrips keep the route endpoints aligned. The initial
SVG background failure in version 4 is preserved with the other failed renders.
The 1366px viewport with an open sidebar wraps some fixed labels; full narrow-screen
readability is not claimed. The default 1512px desktop view is readable.

See the [science journal](../experiments/household-video-live-flow-20261130.md)
for exact validation attribution, evidence manifest and open provider boundaries.
The original six-card/two-chart workload section remains separate and unchanged.
