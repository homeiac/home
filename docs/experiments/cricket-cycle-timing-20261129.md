# Video end-to-end timing and conditional remaining work

Date: 2026-11-29 (America/Los_Angeles). Refs #250.

## Scope and accounting

This reporting change extends the existing Video processing section in Knowledge
Index. It preserves the six equal summary cards and two equal backend charts in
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

## Delivery status

Source implementation, local tests, reviewed publication, Flux deployment,
independent served-query verification and rendered browser verification are
separate acceptance steps. Live acceptance is pending for this change. The
implementation owner supplies authoritative aggregate metrics; this change does
not start workers, renew a lease, alter source limits or create another store.
