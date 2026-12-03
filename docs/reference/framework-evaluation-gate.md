# Framework evaluation gate

Before custom implementation of a new or materially changed subsystem, research
maintained solutions beyond the tools named by the user. This is a required G1/G4
check, not a suggestion to investigate a framework after custom code fails.

Use existing research/decision documents and the existing workload CLI; no new
registry, service, runtime dependency or production interruption is required.
For this gate itself, the existing CLI/checker and pytest mechanisms are reused.

## Required evidence

1. State the original outcome, work item, exact scope and required capabilities.
2. Search by those capabilities, not just the current vendors. Archive search results,
   official documentation and maintenance/version observations with retrieval dates.
3. Compare the current system and relevant maintained frameworks. For every
   requirement record `supported`, a demonstrated `gap`, or `unknown`; include
   adoption/migration effort, operational fit, data/result reuse and maintenance.
4. Prefer supported configuration or thin integration. Before rejecting the strongest
   candidate, use a representative bounded probe for uncertain behavior that could
   change the decision. Retain the command/input/output or authoritative documented
   blocker. A package not already being installed is not a capability gap.
5. Select reuse, justify rejected alternatives, and restrict custom work to specific
   proven gaps. Preserve source ownership, replay and existing results during migration.
   If no relevant framework is found, retain negative search evidence rather than
   fabricating candidates. Unknown fit cannot justify custom implementation.
6. Run the checker below **before** custom implementation. The reviewer inspects the
   actual evidence, records the receipt/hash and rejects unsupported conclusions.

For distributed video work, searching only existing FFmpeg wrappers and worker
scripts misses the framework question. Evaluate established video/data processing
frameworks against distribution, frame/PTS fidelity, checkpoint/retry behavior,
existing-result reuse, resource placement and storage requirements. This is not a
mandate to select Daft, Ray or any particular product for every problem.

## Record and command

Save a JSON record beside its archived evidence. Evidence references are
`{"path":"research.md","sha256":"<actual file digest>"}`; relative paths resolve
beside the record. Their content must support the claim, not merely state approval.

| Field | Required content |
| --- | --- |
| `version` | `1` |
| `work_item`, `scope` | Exact identifiers used by the implementation and checker |
| `evaluated_at_ns` | Actual evaluation time, before implementation; never backdated |
| `requirements` | Nonempty unique capability IDs tied to the user's outcomes |
| `searches` | Each has `query`, covered `requirements`, pinned `evidence`; together cover every requirement |
| `candidates` | Unique `id`, `kind` (`existing`, `framework`, `custom`), requirement-to-verdict `coverage`, pinned `evidence`, `adoption_cost`, `maintenance` |
| Framework candidate | Also `official_sources` (official HTTPS URLs); archive the material actually read |
| Existing candidate | The current system must be assessed, including relevant supported configuration |
| `no_framework_found` | Pinned negative-search evidence if no framework candidate exists |
| `selected`, `selection_reason`, `reuse` | Candidate ID, evidence-backed choice, and candidate IDs reused |
| Rejected candidate | `rejection_reason` unless selected or explicitly reused |
| `custom_work` | List of `requirement`, `framework` candidate ID, `reason`, pinned blocker/probe `evidence`; cited coverage must be `gap`, not `unknown`. Framework ID is null only with negative-search evidence |
| `revisit_when` | Conditions invalidating the decision, including changed scope/constraints |

Every requirement must be supported by selected/reused non-custom capabilities or
covered by the explicitly evidenced custom scope. Selecting custom code requires
at least one such gap. A broad “custom pipeline” decision does not justify rebuilding
framework-supported scheduling, retries, codecs, transport and storage.

```bash
python scripts/perf/workload.py check-framework-evaluation \
  --evaluation path/to/framework-evaluation.json \
  --work-item issue-or-outcome-id --scope exact-implementation-scope
```

The command exits nonzero on absent evidence, hash changes, missing alternatives,
incomplete capability searches, unproven gaps, unresolved requirements or scope
mismatch. It emits the exact evaluation SHA256 and defaults to the actual clock.
For auditing already-started work, supply `--implementation-started-ns`; a later
evaluation fails. `--at-ns` exists for deterministic offline fixtures only.

This checks record consistency, not truth or historical authenticity. A copied
approval, plausible URL, fabricated timestamp or passing checker test is not proof
of framework suitability. Review the primary sources and native probe outputs.
Scope/assumption changes require reevaluation. Routine unchanged-design fixes can
reuse a reviewed record with a documented impact check. Do not stop healthy work,
repeat settled research or require another user approval merely to run this check.
