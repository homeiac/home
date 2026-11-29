# Cricket G3 architecture checkpoint review

Decision: **G3 approved for G4 detailed-design drafting only**.
Recorded: 2026-11-28 11:15 PST (19:15 UTC).
Manager: playbook/architecture chat `01a22334-71a9-75b1-a461-a7f40301aa39`.
Implementation owner: cricket chat `01a2234f-7b69-78a1-99cd-3e11a4b32789`.
Work item: [#250](https://github.com/homeiac/home/issues/250).

## Submission and evidence

- Exact submission: `dd93685d24c175c56714e12c7246ba1174dd2740`, branch `codex/cricket-g3-architecture`.
- [Architecture](https://github.com/homeiac/home/blob/dd93685d24c175c56714e12c7246ba1174dd2740/docs/architecture/cricket-d1-g3-20261128.md), SHA-256 `7b0a120536c6d7e9b2630002f8ce4eb4f21686f5e1adabaf631f3b6861d4cc30`.
- [Fresh-review index](https://github.com/homeiac/home/blob/dd93685d24c175c56714e12c7246ba1174dd2740/docs/reviews/cricket-g3-audit-index-20261128.md), SHA-256 `6489d68512c8d14fbf7a8aa6be5dafb0888cfaa76eb14e33b8ed11920526c0bc`.
- Prior [G2 approval](cricket-g2-review-20261128.md) and [stage contract](../methodology/implementation-stage-gates.md) at `846a893e352c97c21b1fbadfbbe29c5c043e9ad2`; published shared baseline remains `90c59ffa`.

The manager read both exact files, verified both hashes, parsed Markdown and checked
all 12 local links against the submitted revision. Whitespace checks passed; only
two documentation files were added over approved G2, leaving earlier plans,
discovery and code unchanged. The saved private historical deployment receipt
matched digest `a57a0a0b36690f77e5f2e35a92cbb6ebd2405ca531e70f30c480e36f03de12fa`;
one embedded source string matched the stated historical server digest
`c910a9180b429b993f268cb7c4b34de5014246646455782e1e895c445819c724`.
This verifies saved bytes, not present deployed equivalence or operational ownership.
No fresh snapshot, model, workload test or service/device operation was performed.

## Review decision

Independent reviewer `cricket_discovery_gate_audit` assessed the submission against
approved G2, published contracts and the stage contract, including pinned legacy
search and current publication source. It found no blocking architectural
contradictions and recommended G4 drafting only. Both the cricket mentor and
Knowledge Index confirmed their bounded reviews at exact `dd93685d`; neither
performed runtime or semantic evaluation. The manager concurs.

| Area | Accepted architecture and remaining boundary |
| --- | --- |
| Authority/reuse | Immutable observations, private references, effective assertions and projections remain distinct. Existing ledger, GUI, native binder and PostgreSQL/OpenLABEL writer are reused; historical source mapping is partial. |
| Interfaces | I1–I8 define access, evidence identity, correction, stored query, publication fencing, projection and observation contracts without claiming an implemented schema/service. |
| Query semantics | Q0 retains legacy suggestion meaning; Q1 allows unknown actors; Q2 requires supported bowling and Adil attribution; Q3 adds supported same-delivery dismissal and credit; Q4 separates run-outs. Legacy code confirms the broader category cannot supply strict credit semantics. |
| Correction propagation | Effective fields change membership, including entry into new filters. Relevant edits revalidate dependent delivery/credit support without deleting explicit corrections. Publication lag remains visible. |
| Lifecycle/publication | Exact referenced evidence, current access/deletion, producer conflicts, native completion and independent readback remain required through restore/rebuild. Concrete protocols are G4 work. |
| Operations | Actual-caller traces, correction-lock/query/playback/publication costs, bounded controls, drain and rollback are required; no unmeasured capacity or performance claim is accepted. |
| Shared consumers | Component/depiction scope, existing GUI behavior, producer composition and optional vector projections remain protected. |

## G4 deliverable and permitted scope

Author concrete representations, adapters, predicates, dependency rules, outcome-to-
fixture mappings, tracing/control contracts and migration/recovery design within
these architecture boundaries. Carry A01–A07 with owners and blocking conditions.
Read-only source/document investigation within detailed-design drafting may continue.
Keep semantic-dependent choices conditional on the separately authorized evidence
audit; a design cannot manufacture labels or a model winner.

Two independent-review clarifications are mandatory in detailed design:

1. Define Q4 as Q2's supported Adil-bowling prerequisites plus a supported
   same-delivery completed run-out. Unknown/other bowlers and attempted run-outs
   cannot become matches through the shortened architecture-table wording.
2. Specify coherent correction/access/publication generations and transaction
   boundaries. Include a dependency matrix for actor, role, outcome, credit and
   observed timing edits, explicit clears, concurrent publication/rebuild and
   filter entry/exit. Preserve explicit reviewed values while invalidating
   incompatible derived support; stale receipts cannot certify current assertions.

Also resolve the credit/association evidence rubric and timing uncertainty, manifest
reference/GC/recovery protocol, tenant/read-write enforcement, correction latency,
retry/cancellation behavior and actual-path trace/control fixtures. Service bindings
A01/A02 remain unresolved; reviewer status, configured credentials or old deployment
work do not assign a production operator. A03–A07 remain unimplemented/unverified.

Submit exact G4 artifacts and a fresh-review index before advancement. This approval
does not permit B01–B03 collection/annotation/evaluation, implementation, PR #301
changes, merge, model/extraction/device trials, production writes, service/feed
changes, deployment or capacity adjustments. Protected 4 Metal / 3 RTX / CPU 0,
Coral ownership/readiness and still-fawn concerns are unchanged. Material changes
to scope, authority, evidence, interfaces or operating assumptions reopen affected
gates; record a superseding decision rather than broadening this one retrospectively.

## Reusable implementation findings retained

The concrete legacy-category mismatch illustrates why a reused endpoint needs a
semantic contract, not only a matching name. The merged historical server illustrates
why deployment correspondence is established per artifact/release rather than by
assuming a whole branch is live. Correction overlays illustrate two separate checks:
discover newly matching rows and revalidate support for dependent relationships.
These findings are carried into G4 acceptance; their implementation remains future
work, not a new runtime capability asserted by this review.
