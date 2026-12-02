# G4-S1 disposable cricket stored-query adapter

Date: 2026-11-28. Issue: [#250](https://github.com/homeiac/home/issues/250).
Status: **implemented and mechanically tested; G5 review pending**.
Base: `43e0d7862617b020fc1e1ed7748c6df36fd13198` (current master at checkout).

The [manager admission at `3af506dd`](https://github.com/homeiac/home/blob/3af506dd424d814b3a985eeef5547b38b94626ba/docs/reviews/cricket-readiness-review-20261128.md)
explicitly permits this synthetic slice while leaving real-media evaluation and
production integration closed. Logical inputs come from
[G4 at `7f741af3`](https://github.com/homeiac/home/blob/7f741af3bef852e384d0a74718f558242de58226/docs/plans/cricket-d1-g4-design-20261128.md).
The [incomplete readiness receipt](https://github.com/homeiac/home/blob/ac3a8e1e3256ae56e487d7f34d9ddc0e35fd8271/docs/experiments/cricket-g4-readiness-20261128.md)
and its custody/playback/snapshot limitations remain unchanged.

## Implemented boundary

[`synthetic_query.py`](../../scripts/knowledge-index/cricket/synthetic_query.py)
owns a new temporary SQLite ledger and fixed synthetic owner/album. It reuses
actual `Ledger` proposal/override semantics and accepts only an owned temporary
path plus fabricated access/native/evidence providers. Explicit in-memory support
claims bind source/field/evidence dependencies; generic event acceptance cannot
create them. No production route, DDL, canonical vocabulary, UI or writer changes.

Q2 requires supported Adil bowling identity and action. Q3 additionally requires
an explicit supported delivery link, completed dismissal and matching bowler credit.
Q4 inherits Q2 and requires a supported linked completed run-out; attempts and
run-outs do not become bowler wickets. These are mechanical predicates over supplied
synthetic assertions, not recognition, a dismissal-method rubric or cricket truth.

Queries read a complete **authorized** scope inside one actual ledger transaction;
they do not select candidates from an old projection. Field/source dependencies
and current fabricated native/evidence generations govern support. Corrections,
clears, dismissal/undo and reconciliation use existing ledger code. Playback padding
does not itself invalidate observed action support. Independent reviewed identity
can survive a native reassignment while the dependent native claim becomes stale.
Active authorized video events whose source version no longer matches are retained
in `unmatched_or_unknown` and `coverage.source_version_mismatched_events`, with
`status=partial` in both local and simulated projection views. This accounting does
not require any support claim. Denied rows remain absent; dismissed and superseded
rows remain intentionally excluded from query candidates. A complete response
describes the bounded stored-query scope, never semantic completeness of the video.

A simulated projection compares complete current source/event scope and withholds
matches whose required action **or linked outcome** is missing/stale. Its scope and
claim-state fields are current diagnostic inputs; this is not a canonical wire
format or verified publication receipt. Claims/projections are in-memory experimental
inputs, not persisted review history, an approved shared ontology or a security
boundary against hostile Python callers.

Row/serialized snapshot/response byte limits, finite elapsed deadlines, SQL progress
cancellation and a final post-encoding check fail with an explicit incomplete
scope and no partial match prefix. These fixture controls do not bound production
heap usage or establish a measured SLO. Synthetic run/attempt/mode traces follow
snapshot, support, predicate/grouping and response; failures append their reason.

## Validation and review corrections

The first suite passed 17 tests and 7 subtests. Subsequent independent review found
gaps that this result did not cover:

| Finding | Failed behavior and fix | Regression evidence |
| --- | --- | --- |
| Linked outcome freshness (K and challenger) | An action could match from newer linked outcome support despite that outcome being stale in the simulated projection. Every successful predicate path now requires current projection entries for both endpoints/source bindings. | Distinct-endpoint Q3/Q4 late-support and missing-target cases; unrelated unaffected match stays visible. Reviewer reproductions failed before and passed after. |
| Unauthorized budget influence (challenger) | Denied rows consumed the scan budget and changed observable completion. Authorization now filters SQL before materialization/accounting. | Adding a denied source/event leaves the authorized response and row budget unchanged. |
| Invalid budgets and late cancellation (challenger) | NaN disabled the deadline, noninteger/bool limits were accepted, and cancellation during response encoding returned complete. Validate finite positive seconds and positive integer sizes; recheck after encoding. | Saved failing-before run: two test failures plus seven subtest failures. All corresponding regressions pass after fixes. |

M found no blocking Q2–Q4/correction issue in the initial focused review, explicitly
limiting it to supplied fabricated assertions. K closed its projection finding after
an independent reproduction and 21 tests/16 subtests. The challenger rechecked all
fixes and independently passed 26 tests/25 subtests before the final DNS guard was
added. These intermediate reviews are not exact-head approval or semantic evidence.

Initial committed verification at `215abf39`: **51 tests and 45 subtests passed, zero failures/skips**,
including the new adapter plus existing ledger and reconciliation tests. Coverage
for the new module: **100% of 224 statements and 60 branches**. Black check passed.
The run emitted a pytest-asyncio configuration deprecation warning and a SQLite
unclosed-connection ResourceWarning during the existing compatibility suite; those
warnings were retained, not reported as absent or silently fixed outside this slice.
No full repository/PG suite or live service verification was run under this scope.

Manager G5 review independently reproduced those results and verified the initial
archive, then found a further P2: source-version-mismatched events disappeared from
local query accounting, producing an apparently complete empty result. The initial
exact-head mentor/KI reviews did not cover that gap and are not approval of this
revision. Added tests reproduced **five failing subtests** before the fix. The
adapter now separates active rows from current-version eligible rows and includes
the version gaps in unknown/coverage accounting even without claims or a projection.
Regression cases cover Q2–Q4, no-claim and supported rows, an otherwise current
simulated projection, restored source version, and denied/dismissed/superseded rows.

Revised owner verification: **53 tests and 50 subtests passed, zero failures/skips**;
**226 statements and 60 branches, 100% coverage** for the new module. Black check
passed. The same warning categories remain in the saved run. The guarded actual-path
trace was repeated with ten zero-call guards and the same 1→0 correction result.
This fixes local response accounting only; no production interface was introduced.

Reproduce from the repository root with an existing environment containing pytest
and pytest-cov:

```sh
PYTHONPATH=scripts/knowledge-index python3 -m pytest \
  scripts/knowledge-index/cricket/test_synthetic_query.py \
  scripts/knowledge-index/cricket/test_ledger.py \
  scripts/knowledge-index/cricket/test_reconcile.py \
  --cov=cricket.synthetic_query --cov-branch --cov-report=term-missing -q
```

The actual adapter/correction trace exercise returned one Q3 match, then zero after
an explicit actor clear, with changed local watermark. All ten fail-on-call guards
reported zero unexpected calls: socket/DNS, subprocess, URL access, prepare/decode,
analysis/worker dispatch and publication. Tests also deliberately probe the guards
to verify they raise before dispatch. This is evidence for exercised fixture paths,
not general sandbox/security certification. Synthetic IDs are never native identities.

## Evidence and remaining claims

Private synthetic archive:
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/g4-s1-synthetic/`.
No private media or real ledger/claims were read or copied for this slice.

| Saved artifact | SHA-256 |
| --- | --- |
| `receipt.json` | `4c7e0935b8c644ca0e7d20d9c7c4914c89c7f67175555f1618fe6ef839a970a3` |
| `manifest.json` | `9c6949bec8449487a527a158757320c566eb21fa3f8015896b7259c57ec7bc5e` |
| `trace-guards.json` | `2a14b6cd47e4223d4d6826882eed72eda492204ffec3391cf064ede442f23dd8` |
| `before-bounds-fix.log` | `2ca4024fd3d9a8ca1cf69918149683ed63b5e743d0d539a497d042ba5e5dde1e` |
| `final-contract.log` | `59cee69012cc22978632e33b61feb665665485b31da076d7f6cc6dd02534f1e4` |

The receipt pins both Python source hashes. The linked-endpoint failed-before
reproduction is reviewer/chat evidence, not falsely presented as an automatically
captured earlier log. Failure versions/results remain separate from final success.

The G5 source-version revision has a separate private archive at
`~/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-28/g4-s1-source-gap/`;
the initial archive above is unchanged. Its receipt pins the revised source/test
hashes, with the failed-before and final logs kept separately:

| Revised artifact | SHA-256 |
| --- | --- |
| `receipt.json` | `ac128fe0188fc493e958f9916ff5b7929b7742537655a5e8b403bf8feedf63e8` |
| `manifest.json` | `b7e150832dd840a4754c39f4bcd93889995e66a24ce24e2d83a226b7f9119dd6` |
| `before-source-gap-fix.log` | `9edf7c9485ae398864d85f90e94635c0962bfa9104bad8d1ff219a30c473068e` |
| `final-source-gap-contract.log` | `eadd3220a521957df92454fcb2d10577ff18778889b59dc173497e8a987f10c3` |

The repeated `trace-guards.json` retains the hash listed in the initial table.

Mechanically verified: supplied Q2–Q4 predicates, correction membership/dependency
behavior, native/evidence invalidation, projection coverage/freshness, bounded
failure, synthetic trace propagation and no guarded dispatch on exercised paths.
Still provisional: evidence adequacy/semantic accuracy, dismissed-participant/method
representation, durable claim review/undo, real provider epochs/tenant controls,
canonical mapping/readback, retention/GC, media capability, custody and production
performance. A01–A07 remain for those scopes. No B02/B03 labels or quality scores,
production completion, runtime allocation change, PR #301 modification, merge or
deployment is claimed. Submit the exact head and draft PR for independent G5 review.
