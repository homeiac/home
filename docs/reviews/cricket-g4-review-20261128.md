# Cricket G4 design review and readiness admission

Decision: **conditional design accepted; implementation admission withheld**.
Separate next scope: **B01 readiness preflight only**, as bounded below.
Recorded: 2026-11-28 11:24 PST (19:24 UTC).
Manager: `01a22334-71a9-75b1-a461-a7f40301aa39`.
Implementation owner I: `01a2234f-7b69-78a1-99cd-3e11a4b32789`.
Issue: [#250](https://github.com/homeiac/home/issues/250).

## Exact design and review basis

- Submission: `7f741af3bef852e384d0a74718f558242de58226`, branch `codex/cricket-g4-design`.
- [Detailed design](https://github.com/homeiac/home/blob/7f741af3bef852e384d0a74718f558242de58226/docs/plans/cricket-d1-g4-design-20261128.md), SHA-256 `d5bee05c0cf1e5d974dc8d83dcfc1b798f9757fe4988a258b13e2d965739e8a1`.
- [Audit index](https://github.com/homeiac/home/blob/7f741af3bef852e384d0a74718f558242de58226/docs/reviews/cricket-g4-audit-index-20261128.md), SHA-256 `7e8d9d50a2e898f27017ca729f0892955b21fdbca73018fb5ae2281197c7e918`.
- Prior [G3 approval](cricket-g3-review-20261128.md) at `1122652b746b4dee0b7a58c7213b7492813cda95`; [manager stage contract](../methodology/implementation-stage-gates.md).

The manager read both files, verified hashes, parsed Markdown, checked seven local
links and the diff's whitespace. Only two docs were added over approved G3. Source
inspection confirmed `propose` advances event revision and generic `accept` freezes
effective fields without individual claim support. The earlier contrary shorthand
about proposals is retracted; actual independent source/rule/native/support changes
are the relevant no-event-edit cases. No media, workload tests or runtime inspection
was performed by the manager for this review.

Independent reviewer `cricket_discovery_gate_audit` found no blocking logical
contradiction and recommended conditional acceptance, explicitly withholding
implementation readiness. The mentor and Knowledge Index confirmed their design
reviews at this exact head. Native/evidence freshness and canonical scope-enumeration
blockers were revised and re-reviewed; the final reader lease uses GC's fence.
Those are accepted designs, not tested implementations. The manager concurs.

## Accepted invariants and remaining gates

Q4 inherits Q2; strict support is distinct from generic acceptance, field values
and legacy suggestion categories. The dependency matrix preserves explicit edits
while invalidating incompatible links/credit. Local and canonical queries recheck
scoped native/evidence authority and retain independently reviewed identity.
Canonical coverage derives from current authorized scope, independently of the old
projection. Full-scan limits fail visibly; GC respects pins and reader leases.
F01–F14 specify useful semantic, concurrency, lifecycle and control cases.

Implementation admission remains open for concrete provider/epoch contracts,
operational DDL and canonical vocabulary/round-trip mapping, tenant constraints,
retention fencing/lease bindings, cancellation and measured operating budgets.
Candidate text envelopes are not approved shared schema merely because OpenLABEL
can store text. Sequential external checks do not create a distributed atomic
snapshot. Conditional policy/rubric design is not semantic validation. A01–A07
remain owned prerequisites; this decision does not mark G4 implementation-ready.

The owner's existing-evidence admission report identifies mechanisms but no current
readiness receipt: original-video routes exist in retained code; both annotators'
actual motion/audio capability is unverified; the standalone online SQLite backup
helper is identified but current source/WAL conditions are unverified; masking is
specified but not demonstrated. M and the scorer accepted roles conditionally.
The normal review page exposes proposals and is unsuitable for blinded annotation.
The zero-event local bootstrap ledger cannot substitute for corrected live state.

## Explicit readiness-only execution scope

I owns the preflight; M independently checks their own media-review capability.
Use existing authorized source access and the private acceptance archive, with a
new `g4-readiness` run directory, directory mode 0700 and private files mode 0600.
Commit only aggregate findings, method/source revisions, hashes and limitations.
No private media, claims, credentials or infrastructure access material enters Git.

1. **Access and snapshot mechanism:** read current source/access/release and file/WAL
   metadata needed to identify the original-media route and corrected ledger.
   Inspect exact helper entry points; do not instantiate Ledger/Publisher against
   production or invoke deployment helpers. A standalone online backup may create
   at most one new sealed private snapshot only if the current source is verified,
   authorized and can be opened read-only without creating/changing source-side
   files. Bound that operation to 30 seconds and mark any partial destination
   unusable; no live checkpoint, chmod, remount, repair or service restart. If this
   condition cannot be established, request an operator-provided consistent export
   or return the unresolved prerequisite. Never use `immutable=true` to bypass live
   WAL coordination or copy only an active database's main file.
2. **Masking:** inspect or build a local preflight-only metadata allowlist/sealing
   harness and test it with synthetic proposal/correction sentinels. It must expose
   only authorized lineage metadata and hashes, preserve sealed payloads without
   displaying them, and record exposures. Run no production adapter/schema change.
   Do not inspect real sealed payloads before demonstrating the mechanism. The
   custodian/annotator dual role does not itself establish blinding.
3. **Temporal capability:** use at most **one already-exposed DEV original** from
   CRK-FX-DEV-01, via a metadata-only direct-original handle. Cap playback to two
   source minutes and ten active minutes per semantic reviewer, one playback per
   reviewer at a time. These count toward G2's overall limits; do not select HOLD or
   targeted diagnostic assets. Ordinary client playback decoding is authorized;
   analytical frame extraction, ASR, models, embeddings and derived clip export
   are not. Record whether continuous motion, relevant audio and time controls
   actually reach each evaluator. A player running, screenshots or saved answers
   alone cannot certify temporal review. Record no outcome labels or semantic score.
4. **Receipt:** submit a versioned readiness record within one bounded session of
   at most 30 active owner minutes, plus M's capped capability check. Retain exact
   source/operation references, access/snapshot/masking results, reviewer receipts,
   private evidence digests, exposures, failure reasons and proposed next scope.
   Existing G2 source/minute/reviewer caps and stop rules remain ceilings. Missing
   access, uncertain scope, leakage, an unsafe copy path or unobservable audio/motion
   stops the affected operation and stays an explicit gap; do not improvise a new
   analysis pipeline to make the preflight appear successful.

The source authority remains authoritative; no privilege escalation, access changes
or service interruption is admitted. Ordinary read-only API access/logging does not
constitute permission for inference, writes or new workers. Protected 4 Metal /
3 RTX / CPU 0 and incumbent reservations remain unchanged.

This is an explicit new bounded evidence scope, superseding the former drafting-only
restriction for these operations alone. It is **not blanket B01–B03 admission**:
no holdout selection, independent truth labeling, baseline scoring or full audit
snapshot collection beyond the one conditional readiness copy. Submit the receipt
before requesting the full audit. Canonical production writer ownership and new
N/E services are not prerequisites to private review of authorized originals, and
must not turn this preflight into a deployment exercise.

No strict-query implementation, schema migration, PR #301 change, merge, model/device
trial, production publication, feed change or deployment is permitted. Any disposable
adapter implementation requires a separate named scope, synthetic providers and
disposable targets. Material evidence/authority/design changes reopen affected gates.
