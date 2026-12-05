# Independent rough chunks on Piglet

Two videos exercised fresh rough descriptions over their existing, validated
frames and context. Each had two independently claimed chunks followed by one
video summary. The first ran through Mac Daft; the second ran through native
Daft in the existing signed-in Codex pod on Piglet. All six requests returned
and saved their results. These are two examples, not a completed library rollout.

Piglet owns the existing PostgreSQL task and attempt records. Task identity
includes source version and exact input revision. The server binds the raw answer
to its owned video and chunk; the worker cannot choose a different owner at save
time. Typed result insertion and task completion share one transaction. Summaries
reference the exact saved child revisions through the existing relational keys.

Daft 0.7.26 supplies ordinary computation retries. A separate actual-framework
probe failed twice and succeeded on its third invocation with `max_retries=2`.
The same durable claim ID survives those retries. An already-started external
request is recovered or held, never blindly sent again. This adapter adds task
handlers to the existing queue; it does not introduce a replacement queue.

Actual errors were retained and corrected. An input checksum comparison initially
mixed two JSON encodings and failed before provider submission. The first summary
also echoed its supplied child descriptions. The binder now selects only the
single owned scope, records ignored extra scopes, and preserves the original raw
answer. The saved response was recovered without another provider call. Missing
or duplicate requested scopes still reject.

Five scope tests pass. Earlier actual PostgreSQL qualification retained fourteen
claim, ownership, concurrency, replay and rollback cases. Live final readback
returned twelve source-current typed rows across the six operations. The Piglet
requests took about 30.2, 30.6 and 60.8 seconds at the client; this includes network
and provider time and is not a GPU-compute measurement. No new pose, face, audio
transcription or local GPU inference was needed for these examples.

The runtime is isolated under `/state/rough-general` in the existing Piglet pod.
Its existing ChatGPT sign-in stays in place; no credentials were copied. This
finite launcher is not yet a persistent full-library supervisor. Native intake
for unsaved examples and general-library admission remain open implementation work.
Existing cricket rough workers continue separately.

The health timer, Grafana view and four alert rules are deployed in
[PR 452](https://github.com/homeiac/home/pull/452). Actual served queries and browser
rendering show held/failed work, claim expiry, progress and physical-host receipts.
Alerts use the existing notification route; email delivery was not separately
tested. The monitor makes no processing mutations.

Fresh trace readback exposed a separate infrastructure outage: Tempo's still-fawn
VM was in `internal-error`, leaving no ready service endpoint. Collector
acknowledgements and local span journals remain recorded, but the new two-video
trace readback is not claimed complete while that outage persists. No model work
was repeated to recreate telemetry.

Private evidence remains in the owner's `.local/general-scale` directory:
`daft-native-retries-001`, `queue-qualification-001/002`, `finite-release-001` through
`004`, `finite-workers-001`, `piglet-workers-001`, `piglet-worker-runtime-001`,
`mac-end-to-end-001`, `piglet-end-to-end-001/002`, `health-served-002`, and the
`tempo-health-001` / `tempo-node-001` receipts. This is operational evidence for
rough candidates, not calibrated confidence or accepted action accuracy.
