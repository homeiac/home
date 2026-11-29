# Cricket G4-S1 local G5 review

Initial decision: **changes requested** at exact
`215abf39397b193b7577c16ae330a7635fc87659`.
Date: 2026-11-28 (America/Los_Angeles).
Manager: `01a22334-71a9-75b1-a461-a7f40301aa39`.
Implementation owner: `01a2234f-7b69-78a1-99cd-3e11a4b32789`.
Issue: [#250](https://github.com/homeiac/home/issues/250).

## Scope and evidence

Admission is [G4-S1](cricket-readiness-review-20261128.md) at `3af506dd`:
disposable synthetic stored-query mechanics, not semantic or production readiness.
Base `43e0d786`; exactly three added files: `synthetic_query.py`,
`test_synthetic_query.py` under `scripts/knowledge-index/cricket/`, and
`docs/experiments/cricket-synthetic-query-20261128.md`.

The manager read the exact source/tests/report, verified their supplied hashes and
all 15 synthetic archive entries, and independently ran the admitted adapter,
ledger and reconciliation suite: **51 tests plus 45 subtests passed**, with 224
statements/60 branches at 100% coverage for the new module. Existing pytest-asyncio
configuration and SQLite ResourceWarning messages remain disclosed. No full repo
or PG suite, real/private media, live ledger/provider, device or production action
was performed. Executed trace markers carry synthetic mode/run/attempt/stage;
they do not qualify OTel integration, stage-duration or bottleneck instrumentation.

M and K confirmed exact-head bounded reviews and each ran 26 adapter tests plus
26 subtests. Independent manager auditor `cricket_discovery_gate_audit` ran the
combined 51/45 suite and a guarded reproduction that found the additional issue
below. Passing tests and full line/branch coverage did not exercise that contract.
Prior linked-endpoint projection, denied-row budget, invalid-budget and late-cancel
fixes remain valid; this is a separate missing local-view regression.

## P2: local stale-source coverage disappears

In the reviewed `synthetic_query.py`, lines 332–339 exclude authorized events with
a stored/current source fingerprint mismatch from `eligible`. Lines 375–405 build
`unmatched_or_unknown` only from that eligible set. Lines 419–454 populate coverage
only when a projection is supplied. A local query can therefore return complete,
zero matches, zero unknowns and empty coverage after a source-version change.
The stale event is missing from result accounting; without claims even the secondary
claim-state indication is absent.

Guarded reproduction: establish a supported synthetic wicket, change only
`assets.fingerprint` to a new version, query local Q3. Expected explicit stale/
withheld accounting; observed complete response with no unknown/coverage entry.

Required revision: retain authorized version-mismatched events in explicit stale,
excluded or unknown scope and make completeness unambiguous. Regressions must cover
local events with and without support claims, preserve denied-source confidentiality,
and handle dismissed/superseded events consistently. Do not broaden this into a
canonical implementation. Owner may perform this local fix and targeted verification
under the existing G4-S1 scope; resubmit exact code/report hashes for re-review.

## External delivery boundary

The owner reports automatic approval review rejected its push to
`https://github.com/homeiac/home.git`, stating trusted user messages did not explicitly
authorize repository-data egress to that destination. No retry, proxy push or
workaround is authorized by this review. Local exact-head review remains permitted.
The concrete draft PR title/body is prepared locally; external publication remains
pending direct user authorization after the reviewable local work is complete.

No G5 acceptance, merge, deployment, production integration, semantic evaluation or
new media/hardware activity follows from this record. Preserve this finding and
append the exact revision/retest and superseding decision when addressed.

## Superseding local decision at `7bab9494`

**Local G5 technical review accepted** at exact
`7bab949438617da8e0a6aa4e8524d147f54564ee`. External draft PR delivery remains
pending the authorization below; this is not merge or production acceptance.

The revised adapter separates active authorized video events from events eligible
for source-version-dependent matching. Version mismatches remain in
`unmatched_or_unknown` and `coverage.source_version_mismatched_events`, forcing
partial status in both views even without claims or with an otherwise matching
simulated projection. Denied, dismissed and superseded exclusions remain intact.
The P2 above is closed; the earlier finding and results remain historical evidence.

The manager independently reviewed the delta, verified the three supplied file
hashes and all 11 revised archive entries (hashes and sizes), and ran the combined
adapter/ledger/reconciliation suite: **53 tests plus 50 subtests passed**, zero
failures/skips, 226 statements and 60 branches at 100% coverage for the new module.
The existing pytest-asyncio configuration and SQLite ResourceWarning categories
remain. The new archive is `g4-s1-source-gap` beside the original archive; its
manifest SHA-256 is
`b7e150832dd840a4754c39f4bcd93889995e66a24ce24e2d83a226b7f9119dd6`.

The independent manager auditor repeated the original guarded reproduction and
combined 53/50 suite, closing its P2 with no new blocker. M and K each confirmed
the exact revised head and independently passed 28 adapter tests plus 31 subtests.
Restoring a synthetic version string is fixture mechanics, not proof of real
source-byte equivalence. Executed trace markers remain distinct from OTel spans,
timings, performance baselines and bottleneck identification.

Reusable acceptance lesson: test response completeness separately from positive
match correctness. Change source versions without editing events, both with and
without derived claims; verify explicit coverage in every query view and preserve
intentional authorization/lifecycle exclusions. Passing line/branch coverage alone
did not expose this missing contract. Carry this obligation into implementation
acceptance without promoting this disposable representation into a shared schema.

No additional implementation or real-data scope is admitted. Semantic evaluation,
durable claims, actual native/evidence providers, canonical publication, retention,
production instrumentation and A01–A07 remain open. The next external deliverable
is only the prepared draft PR: push `codex/cricket-synthetic-query` at this exact
head to `https://github.com/homeiac/home.git`, then create the draft against
`master`. Automatic approval review previously rejected that action for missing
direct trusted-user destination authorization. The owner must obtain it before
retrying; this local review is neither that authorization nor a proxy-push request.

## Subsequent external delivery

On 2026-11-28 (America/Los_Angeles), the user directly authorized pushing
`codex/cricket-synthetic-query` to `https://github.com/homeiac/home.git`. The
implementation owner published through normal approval tooling and opened
[draft PR #306](https://github.com/homeiac/home/pull/306). The manager independently
read GitHub metadata: open, draft, unmerged, base `master`, exact head `7bab9494`
(full hash above), three changed files. Deploy Docs and Claude Code Review workflow
jobs reported success. This is not a claim that every external review ran or passed.
The earlier publication hold is resolved for this delivery; local G5 scope and
unresolved semantic/production obligations are unchanged. No merge or deployment
follows from publication.
