# Recover group-photo lanes after a peer observation gap

Recorded before the scheduler change on 2026-11-29. The production group
LaunchAgent requested three Mac Metal lanes and three RTX 3070 lanes. One other
Mac lane is reserved for participant work. Returning primary photo work and
higher-priority services retain their existing admission checks.

## Observation and hypothesis

At Unix time 1795977892 the operational group queue showed one running Mac
photo and zero running RTX photos. In the preceding 300 seconds it recorded
three actionable Mac photos and one actionable RTX photo. Across the preceding
hour the counts were 67 and 129. Median elapsed times for those successful
photos were 96.07 and 39.12 seconds respectively. The application log recorded
a production peer-observer failure at 1795977687. A subsequent read at
1795977912 reported the required peer inputs fresh, zero active Mac pet/cricket
workers, no caption recovery backlog, idle media-summary requests, and Frigate
up. The primary-job and identity-face lookups both used indexes and averaged
under 0.01 ms across 20 warm reads apiece.

The current scheduler terminates each lane encountering one blocked or missing
peer observation. Other lanes may continue for the rest of their ten-minute
dispatch. A yield between model requests also discards already validated
batches in the current photo. These mechanics can prolong a short observation
outage. The observations do not quantify their share of the historical rate.

## Treatment and decision

Keep the production model, both independent label orders, action/target
agreement, source freshness checks and existing allocation. Let an unavailable
lane wait within its dispatch deadline without submitting inference. Resume
only after affirmative peer readback. Hold partial answers in the current
call stack during this bounded wait. Return the job uncharged on primary
return, operator pause or expiration while waiting. Record peer wait time
separately from per-photo elapsed time. Verify wait, recovery and stop paths
against disposable SQLite queues with a synthetic model, including a denial
between the two requests.

The deployment owner compares equal before/after windows for the same
remaining-work snapshot, both backend counts, useful reader outputs,
unresolved/withheld/errors and protected peers. Changes in photo complexity
and caller activity must be recorded. Revert the group worker release if
useful throughput or protected service budgets regress. Queue checkpoints
alone support a diagnostic operational ETA; semantic or canonical publication
claims require their own readback.

### Window and selection rules

Use the same 28,589 distinct pending or running photos frozen at session start
for every projected finish time. Attribute a useful photo once to the executing
backend after its current input, stored result, native actor/action bindings and
private reader output agree. Keep withheld, retry, reuse, failure and unresolved
faces visible separately. The prior ten-minute window and current fixed control
have different origins and are reported separately.

Compare the existing capped scheduler (A) with waiting and resumption (B).
Both run three group lanes per backend and preserve the participant lane on Mac.
After the first control, warm B on both backends, observe two five-minute windows,
then repeat A on both backends and reverse to B when justified. Include the
original anchor, face-count mix, validated actions per native detection, errors,
timeouts, and other workload progress in the comparison. Treat a slow old control
as evidence of variability. Do not promote a faster-looking arm if the independent
checks cannot distinguish a real gain from mix, interference or missing evidence.
The fixed-rate ETA assumes the sampled mix continues; the remaining scope includes
both multi-person and single-person photos.

The local dispatcher retains the existing production model, parser and actor
agreement policy. Its exclusive group queue lock and an exclusive operator
rotation lock bound release changes to this one group service. Each swap saves
its predecessor, yields at a request boundary, waits for the writer lock and
checks the primary, participant and metrics service configurations.

### First loaded window and smaller allocations

During warm-up at 3 Mac / 3 RTX, three consecutive Frigate polls reported
3.5, 9.6 and 9.6 skipped camera frames/s versus 0–4.5 in fresh control spot
observations, with a rolling detector mean near 954 ms. Stop this arm and
let its in-flight requests drain. Retain it as a stopped warm-up without
a throughput qualification. Hold RTX group claims at zero while retaining
three Mac lanes and measure camera recovery. Then test one RTX group lane
with the same Mac allowance if the camera recovers. If the pressure persists
with no RTX group requests, investigate other sources before attributing it
to these workers. Look at independently refreshed camera statistics as well
as poll counts, sustained input/processed/skipped rates, and participant work.

The existing group status SQL already groups by state and backend. Publish
its running counts and actual time of observation alongside completed counts,
so Grafana can show current worker claims on both GPUs even during long jobs.
Roll out the reporter separately from the running worker experiment.

Zero-RTX control also recorded camera losses up to 8.6 fps and a later
397 ms rolling detector reading. Retain those events in the control. For
the one-RTX test, compare the distributions of processed/input frame rate,
skips, detector timing, guest CPU pressure, and participant progress to
this immediately preceding control. Stop for a camera outage or sustained
severe drops with detector delay above the control envelope; check distinct
updates and preserve raw readings. A transient skip already seen with RTX
idle cannot resolve causation. If 3 Mac / 1 RTX passes and residual capacity
is plausible, bracket it with 3 Mac / 2 RTX under the same checks. A stopped
or undersampled arm has no qualifying speedup.

### Keep lanes available across inventory refreshes

In the Mac-only trial, once the ten-minute dispatch deadline passed, a
15-face job finished and its healthy lane retired while a 31-face job was
still running. The shared dispatcher waits for its slowest job before a new
dispatch. This explains lost capacity even with fresh peer observations.

Test an opt-in long-lived dispatch with periodic inventory refresh. A process
holding the exclusive dispatcher lock may recover abandoned running claims at
startup. A refresh inside that process must preserve every running claim until
its owner settles it, even on source change or removal. At a request boundary
the existing face, source, operator-pause and protected-workload rules apply.
A bounded overall horizon, finite call timeouts and a safe rollback remain.
Complete the concurrent ownership, stale-source and preemption regressions
before any live test. Compare actual active lanes after the ten-minute
boundary as well as consumer-verified output under the same service budgets.

If even one continuously occupied RTX group lane loses the camera budget,
test a request duty limit on that lane before changing the shared model
server. At 50% duty a completed model request is followed by an equal
interval during which the photo worker makes no RTX request. The GPU remains
available to other clients. Time both work and pacing, reuse the exact
weights/model request and agreement checks, and check pause/primary/peer
eligibility again before the next submission. Carry the timer across photos
inside the lane, including failed requests. First test the unpaced lane, then
a reduced duty and bracket any promising result against the nearest control.

### Corrected protected baseline

The original production group service had three Mac and three RTX lanes at
full duty, alongside one Mac participant lane. The user explicitly asked
that this baseline keep running. The earlier operator treated the occupied
group lanes as removable trials and took RTX below that floor. That violated
the scaling playbook. Record those windows as diagnostics only. Restore
the three full-duty RTX group lanes and three Mac group lanes with the
tested dispatcher recovery fixes. From this point, service-pressure alerts
hold additional demand; they do not authorize reducing the baseline. Observe
the restored workload, current outputs and camera impact side by side. An
experimental increment requires separately measured surplus capacity.
