# Generic rough enrichment: finite end-to-end slice

The generic layer reuses retained ingest frames, detections, available poses,
tracking, captions, saved transcript segments, and cached location metadata.
It enriches existing baseline chunks and the sampled video together. Optional
roles use the same request; no role-only, face, pose, or transcription calls are
introduced. Cricket evidence remains an additional, unchanged specialist layer.

On 2026-12-04, four development examples completed the full path: guided-walk
context, landscape, performance, and cricket. Four ordinary multimodal requests
produced 4 video sets and 52 chunk sets from 92 distinct selected retained frames.
All four were published in the existing evaluation tables, replayed with identical
ACKs, and independently queried through current source and binding fences.
This is finite candidate indexing, not general-library scale qualification.

## What a query returns

- Each video/chunk has descriptions, setting, activity, audio summary, evidence
  timestamps, coverage caveats, reconciliation with the older caption, and optional
  actor observations. Overlapping chunks are correlated evidence.
- Optional roles include center of attention, audience, participant, performer,
  and evidence-supported speaker/presenter/demonstrator/guide candidates. Omission
  is valid when attribution would need extra investigation.
- Saved ASR remains separate from visual evidence. Eleven saved segments were
  reused in the guided-walk example. There is no diarization or verified link
  between a voice and a pictured actor.
- Cached locations and explicit human context retain their provenance. A supplied
  guide label is not independent model discovery and has no usable model score.
- Thirty-six native face records were associated with uniquely containing sampled
  actor boxes. These are same-frame association candidates, not 36 people or
  verified names. Native person IDs were null; no identity propagation was added.
- Scores are uncalibrated model self-assessments. Invalid/unknown claims have null
  usable scores. The immutable raw response is always retained.

The guided-walk response had 25 role entries across its video/chunks: seven were
rejected, nine carried supplied guide context, and fourteen retained usable model
self-scores. These categories overlap. Review found one clothing mistake repeated
in nine scope appearances. Queries preserve those raw values/scores and mask the
nine usable appearance scores with exact review annotations.

The performance example retains useful group descriptions but zero individually
attributed roles: 222 fragmented track IDs are not 222 people. Its 40 baseline
chunks are largely flash/cut fragments, not 40 meaningful events. The generic
cricket description underdescribes delivery/equipment; it cannot erase the saved
specialist observations. Conservative omission is not evidence of absence.

## Execution and publication

The composition uses maintained BoT-SORT on existing detections where saved
tracking is unavailable, existing native pose conversion, and the established
baseline clip planner. MMAction2 remains the action-model component of the wider
pipeline; it does not independently supply this entire ingestion workflow.

`general_discover.py`, `general_fetch.py`, and `general_context.py` read existing
authorities. `general_context.py --user-context FILE` accepts private explicit
human context keyed by exact asset ID. Old caption, ASR and cached metadata
associations are path/alias plus size hints; they are not newly proven original
content bindings. Exact old caption input pixels were not established.

`general_prepare.py` and `general_finalize.py` freeze the retained witnesses,
scope/track/face bindings, prompt and schema. `general_infer.py` uses Daft and the
existing signed-in subscription adapter. It refuses automatic resubmission of
an existing request. The requested model is recorded; a resolved model revision
was not emitted by the CLI. `general_rebind.py` can explicitly repair saved
response binding without inference, preserving both contract versions.

`general_publish.py` stages immutable successor bundles, reconstructs input pixels,
checks current native source/face and specialist authority, seals host evidence
before PG insertion, and reads committed data on a fresh connection. It writes
only append-only evaluation rows; existing current pointers and queue ownership
are unchanged. `query_general.py` returns raw and usable results separately.
Its type-aware JSON comparison permits JSONB numeric normalization such as
negative zero while rejecting boolean-to-number substitution.

The server needed an isolated schema/renderer overlay. Seven pinned Linux wheels
include JSON Schema 4.25.1 and Pillow 11.1.0, matching the original page renderer.
Every overlay file is verified before import. Existing Python environments were
not changed. Bootstrap crash recovery is not qualified by this slice.

`complete_general_slice.py PLAN` publishes only the explicitly listed finite
sources, proves exact ACK replay, and queries each result. The private plan names
the worker config, pinned validator receipt, input roots, optional successor
bindings, and review artifacts. `verify_general_outcome.py` performs a fresh
query-only final verification. None of these commands scales or enqueues work.

## Evidence and limits

Seven focused tests pass, covering scoped evidence, unknown/confidence handling,
ACK replay/conflicts, and JSONB type preservation. Independent review also
reconstructed all 24 pages, checked the 36 face links, challenged source and
publication guards, and read all four committed runs and host manifests.

The private owner outcome is
`general-slice/final-readbacks/1796409651672641000/outcome.json`.
The independent final outcome SHA is
`a4eaabe3d768b658e9e45d931afdb37d42b23c92822e86ceffc97642e80c758f`.
Private input/answer pixels, transcript, native IDs and raw review artifacts are
not committed. Reviewer registration preceded its substantive work; root intake
and an initial helper write preceded root registration. Later evidence capture
does not retroactively establish preregistration.

Actual SDK traces cover provider requests, claim binding, publication validation,
transfer/fsync and remote validation/commit/readback. All four trace IDs were read
from Tempo; the guided-walk expanded waterfall was visually checked in Grafana.
Failed binding/publication attempts remain visible. Provider queue/network/model
time is unsplit; transfer includes host fsync; remote publication includes more
than PG time. Reused earlier extraction has no new measured extraction spans.
The trace extent includes later repairs and idle gaps, not only model elapsed.

The existing dashboard can inspect these trace IDs; its six-card campaign totals
still describe the separate 633-video cricket workload. This finite evaluation
does not increment those totals or create a general campaign executive row.
No general scaling, calibrated accuracy, complete temporal coverage, named
identity accuracy, or login-free worker reboot qualification is claimed.
