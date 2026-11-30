# Video end-to-end timing and conditional remaining work

Date: 2026-11-29 (America/Los_Angeles). Refs #250.

## Scope and accounting

This reporting change extends **Video processing · household library temporal
evidence** in Knowledge Index, covering all 4,483 registered household videos.
Cricket is one separately scoped consumer/closed diagnostic, not the library scope. It preserves the six equal summary cards and two equal backend charts in
their original order, and adds closed-cycle timing and operating constraints.
Household temporal evidence remains distinct from reviewed Cricket highlights,
closed diagnostics, compatible reuse and canonical publication.

The first measured reference comprises eight adopted batches: 80 terminal input
dispositions, 73 new saved outputs and seven metadata withholdings, over
1,138.048 seconds of active end-to-end batch elapsed time. The disjoint wall-clock
phases are 638.780 seconds staging/setup, 435.717 seconds compute/readback and
63.551 seconds postprocessing/adoption. These are batch intervals, not summed
parallel worker CPU-seconds. Failed staging and pauses are reported separately;
they are not credited as successful processing time or hidden as model latency.
The finalized reference uses coordinator release/adoption boundaries; the earlier
1,137.995-second helper sum used batch-end boundaries. The bound eight-cycle
artifact, rather than a handwritten total, supplies the displayed measurements.
Its measured first-start to final-release span is 1,408.184 seconds, including
the recovery gap within that span and excluding later expiry-related idle.

The largest measured phase is staging/setup. Its share alone does not establish
whether network, source storage, admission or another resource caused that time.

Useful new output rate and terminal disposition rate have separate numerators.
Reuse is not a new save. Withheld or failed work does not become useful output.
A terminal-drain estimate therefore does not promise successful evidence for every
remaining video.

## Conditional projection

The eligible-short predicate is positive metadata duration at most 31,000 ms and
positive source size at most 67,108,864 bytes, on remaining pending/running/source-
blocked jobs. Unknown metadata and longer/larger sources remain separate strata.
The denominator is a timestamped native queue snapshot, not the album size or the
closed diagnostic scope.

Any displayed short-cohort estimate is **active processing time**, conditional on
reproducing the measured source mix/profile and continued source access, byte/rate
allowance and compute availability. It is not a calendar deadline. Administrative
idle after an expired allowance remains separate from active cycle throughput.
The user also requested a provisional whole-library scenario before longer/larger
route qualification. Knowledge Index owns the single size/runtime-weighted helper:
original bytes weight staging/setup, attempted original duration weights compute/
readback, with per-source overhead and the measured duty gap. Its calibration is
eight short serial cycles (819,823,181 bytes, 835.870 attempted media seconds,
80 sources), not new long-video measurements or a measured overlapped profile.
The producer exports that helper's optional whole-library result. It is labelled
provisional, with unmeasured longer/larger strata disclosed, and covers unfinished
queue dispositions; existing withholdings remain separate. A fully usable/verified
library finish time remains unavailable. This scenario does not promote capacity,
qualify a long-video route or promise a calendar deadline.

## Initial reconciled snapshot and modelled scenarios

The initial snapshot has 105 saved/reused videos (100 new, five reused), 4,366
unfinished jobs and 12 withheld: exactly 4,483 registered videos. Its unfinished
scope is 3,627 eligible-short videos plus 739 longer/larger, with zero unknown
metadata rows. Withheld work is not counted as usable completion or unfinished
queue drain.

| View | Initial value | Meaning |
| --- | ---: | --- |
| Eligible short, active-cycle pace | 14.33 hours | Conditional terminal drain at eight-cycle active pace |
| Eligible short, elapsed-window pace | 17.73 hours | Same remaining scope, including the measured recovery gap |
| Whole unfinished library | 51.13 hours | Provisional size/runtime-weighted serial-baseline scenario, including 739 empirically unqualified longer/larger videos |
| Fully usable/verified library ETA | Unavailable | Withheld remediation, quality and canonical publication are separate |

The resource owner's renewed time allowance and a recorded source I/O guard hold
can coexist. The dashboard exposes both; a guard hold is not falsely described as
a missing renewal or proof of a particular storage/network bottleneck. Historical
unrenewed administrative idle is displayed separately from that current hold.

## Delivery status

Source implementation, local tests, reviewed publication, Flux deployment,
independent served-query verification and rendered browser verification are
separate acceptance steps. PR [#323](https://github.com/homeiac/home/pull/323) carries this change.
Local validation passed 19 tests plus five subtests, and 44/44 metrics regressions.
The generated PromQL check passed 496 expressions before the final heading-only
change. The shared structural checker passes actual video IDs 302–309.
The initial live measurement/structure acceptance below passed; the subsequent
reference-height and banner follow-up is closed by the v96 video receipt below. Entire did not run: its local CLI
was unavailable and the hook skipped; no Entire pass is claimed. The
implementation owner supplies authoritative aggregate metrics; this change does
not start workers, renew a lease, alter source limits or create another store.


## Live v95 receipt and sequential presentation handoff

PR #323 merged as `66a5199ae5f45e1d0729cb0b24647f04f73fefda`; its full tree
matches reviewed head `62f9f728`. Both independent scoped reviews, both GitHub
Claude runs and the documentation build passed. Entire Gates failed because its
organization credit was exhausted; its agent did not run. No protection bypass
or Entire approval is claimed.

On 2026-11-30 around 00:00–00:03 PST, both existing Flux objects were Ready at
that exact master revision. Independent Grafana readback returned provisioned
version **95**: all **30 video panel definitions matched**, all **50 actual
datasource queries succeeded**, and none were empty. Occupancy/conditional
freshness probes continued to withhold expired reports. The shared checker run
on actual served JSON passed video IDs **302–309** for the six equal 4-column
cards in order and two equal 12-column timeseries immediately underneath.

Rendered browser checks confirmed the household-first heading, counts, separate
backend series, active-versus-elapsed rates, eight-cycle accounting, actual dates,
allowance expiry/renewal/rate/byte constraints and the provisional **2.13-day**
whole-library scenario. The native snapshot and live view agree on 4,483 total,
105 saved/reused, 4,366 unfinished and 12 withheld. The observed current library
state had advanced to an active batch by the final view; it was not frozen as the
earlier source hold or confused with the closed cached trial.

This is measurement/structure evidence, **not exact screenshot-fidelity closure**.
The next sequential owner, Knowledge Index PR #322, identified original photo
heights of four/seven grid units versus video six/eight; it owns that alignment,
following-row positioning and the other workload sections. It also accepted the
inherited banner correction (provisional queue scenario can exist while fully
usable/verified ETA stays unavailable) and one-decimal primary ETA precision.
These known presentation changes must be read back and rendered after deployment.
No measurement depends on the layout heights; existing panel IDs remain stable.
The other workloads must be checked individually rather than inheriting a video
structure pass.

The immutable private `dashboard-cycle-timing-v95` archive contains 13 hashed
aggregate receipts/logs/scripts; manifest SHA256
`6b735dd12e71c3fb435426995625f4f5e3d9ca9b0c4a042e95f27ace8dd2b729`.
Every file digest was reread and verified; directories/files use 0700/0600.
Browser screenshots remain native conversation tool images; no standalone PNG
archive is claimed. No raw original video or model answer was added to this archive.

[Live video ETA card](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?orgId=1&viewPanel=panel-306).
[Live exact whole-library accounting](https://grafana.app.home.panderosystems.com/d/knowledge-index/knowledge-index?orgId=1&viewPanel=panel-328).


## Final video reference-layout acceptance: v96

PR [#322](https://github.com/homeiac/home/pull/322) merged as
`5cfced698f039e462eac4981eff02d0750b4e507`, reviewed head `bf1530a1`.
Its video changes preserve all 30 panels' target expressions, legends and ref IDs.
The original photo geometry/options are reused, including four-grid-unit summary
cards and seven-grid-unit backend charts. The scope banner is corrected and the
primary conditional ETA uses one decimal place.

Independent live Grafana readback returned version **96** with **30/30 video
panel definitions matching source** and **50 successful datasource queries**.
One rolling fifteen-minute rate series lacked the required two observed advances;
that is insufficient progress history, not a query failure or invented zero.
All **23 expiry probes** withheld old current/conditional measurements when the
existing TSDB was evaluated later; this is not future workload observation.

The shared checker passed the actual served video section. A separate comparison
of served video IDs 302–309 against original photo IDs 248–253/273–274 confirmed
all eight panels' x/width/height, row-relative y and complete options match. The
banner correction and one-decimal ETA were checked on that served JSON as well.
Knowledge Index's dashboard owner independently reports an actual Chrome render
at 1,512 px: six 240×144 cards and two 736×258 charts, with visible **2.1 days**
whole-library provisional scenario and **14.3 / 17.7 hours** eligible-short
active/elapsed estimates. This rendered confirmation is attributed to that owner;
the earlier v95 browser checks were performed in this chat.

Final Flux status was Ready on master `815d8cfa7f093b7bd2d177e11f055a3568884229`.
The dashboard and video generator files are unchanged from the verified #322
revision; the newer master is not presented as a new measurement profile.
The exact live whole-library count remains 4,483 = 105 saved/reused + 4,366
unfinished + 12 failed/withheld at this receipt's cutoff. Extraction continues
independently, so later counts can advance.

This closes the video layout, measurement and live-verification follow-up. The
other workload rows retain their own acceptance scopes; this journal does not
turn a sample of their rendered views into blanket visual certification. No
worker, inference, source allowance, canonical publication or model admission was
performed by this reporting work.

The separate immutable `dashboard-cycle-timing-v96` archive has eight aggregate
files; every digest was reread and verified. Its manifest SHA256 is
`b5c4bdc4dcbefc3e21501d1606f2ead17becfa8de31a7bd6221f46b05a938a44`.
It preserves the actual served dashboard, source-bound query receipt, reference
parity and attributed rendered handoff without changing the historical v95 archive.
