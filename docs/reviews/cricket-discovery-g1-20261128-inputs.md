# Cricket discovery audit input index

This index supplies factual inputs for a fresh reviewer. Derive an assessment from
the playbook and submission before reading the manager's separate verdict.

## Revisions and authority

- Original research playbook: `c927165adc9705b6abc17b885ad878730bc5d6a5`.
- Current published playbook/skill: `90c59ffa7bd051d3af4d24cc52fc57e725eccdcf`.
- Submitted discovery and E27: PR #301, `d4e98561b0c58a001a5972aa545b24d6dd04f957`.
- Requested checkpoint: research/discovery and outcome registration before permission to draft the next plan.
- Research: `docs/experiments/cricket-discovery-research-20261128.md` at the submission revision.
- Local implementation receipts: `docs/plans/cricket-shared-workload-checklist.md`, E27, at that same revision.
- Existing product outcomes: `docs/plans/adil-cricket-highlights.md`; evaluate the version in the submission.
- Private evidence pointers and manifest digest: E27. Unavailable private evidence stays unverified; do not infer its contents from reported test totals.
- Manager workflow proposal: [stage gates](../methodology/implementation-stage-gates.md). Its later introduction is not a historical approval requirement.
- Read-only audit authority: no edits, external messages, model execution, merge, deployment or capacity changes.
- Ownership: manager/playbook/architecture chat `01a22334-71a9-75b1-a461-a7f40301aa39`; implementation owner `01a2234f-7b69-78a1-99cd-3e11a4b32789`; historical cricket mentor and Knowledge Index integration mentor are identified in the handoff below.
- Checkpoint history: no earlier sequential manager approval ledger was supplied. The [current submission verdict](cricket-discovery-g1-20261128.md) is separate; derive your independent assessment before comparing it. Earlier PR reviews are scoped evidence, not fabricated G1–G7 approvals.

Retrieve immutable file contents using `git show REVISION:PATH` in a checkout of
the repository. Record the actual file/commit identities inspected. Chat IDs in
the original handoff are context, not permission for an auditor to contact them.

## Later requirement amendments

After the original handoff, the user clarified durable selected keyframe/pose/track
storage, queryable schemas and model-free retrieval of action intervals/attributes.
Worked requirements include bowling/batting bounds, leg/off direction, linked
runs/dismissals/catches, “fishing” technique and same-delivery “fishing and getting
out,” audio start/end/tone and highlights with lots of cheering. The user emphasized
a generic method that discovers such acceptance criteria for different analyses.
These are recorded in the published PR #302 playbook and media storage design.

The user then requested manager checkpoints, with discovery/outcomes first and
approval before later stages, plus fresh-agent audits starting from the playbook.
They clarified that independent discovery should precede steering, rather than
prohibiting later substantive review and manager coordination. Treat these as
current requirements; do not claim they were all in the original brief.

The user subsequently added discovery of available hardware, specifically noting
the Coral TPU initially described as on still-fawn. This requires a dated inventory and stage/runtime
feasibility assessment; it does not select a model or authorize a hardware trial.
The user also requested investigating existing-service integration, including a
possible Frigate feed or asking to stop Frigate if necessary. These are alternatives
to assess with impact/rollback and approval, not authorization to interrupt it.
The user subsequently verified physical attachment to pumped-piglet USB. This
supersedes the earlier location assumption, not the need to verify active ownership
and runtime readiness.

## Original implementation handoff

The following is the complete task prompt used to start the implementation chat,
preserved as evidence of its assigned scope. It is not a new instruction to the
reviewer to execute the implementation or contact its listed chats.

```text
Take ownership of implementing Adil cricket highlight discovery under the updated shared-workload playbook. The user explicitly asked to start this fresh chat, with the previous cricket chat mentoring it, Knowledge Index reviewing integration, and the playbook chat receiving implementation-driven design feedback. Carry the work through research, a bounded pilot, and useful implementation; do not stop at a proposal.

Outcome and agreed product behavior
The existing cricket album contains roughly 1,500 original photos/videos (historical inventory: 633 videos, 867 photos; verify current scope). Help the user find Adil batting versus bowling, batting fours/sixes/Adil getting out, and wickets taken while Adil bowls. Keep run-outs distinct from bowler-credited wickets. Within this album the featured batter may be assumed to be Adil unless corrected; store that as a scoped user rule, never a face-recognition result or a rule about every player. Bowling identity needs its own evidence. Show useful best-effort suggestions with uncertainty and easy corrections; do not require perfect recognition before usability.

Find individual moments in long videos, with editable bounds, ten seconds before delivery/run-up where available, aftermath, and access to the full original. Photos can support posture/activity, not prove motion or a delivery outcome. Preserve originals and stable event IDs. Actor, role, outcome and timing must be independently correctable, dismissible and undoable; corrections survive reruns and publication. Existing playback/review/export capabilities and historical analysis should be reused rather than rebuilt.

Start from current evidence
Read repository AGENTS.md/CLAUDE.md and applicable shared-workload instructions. Fetch the latest master; it must include PR #299, merge c927165adc9705b6abc17b885ad878730bc5d6a5, or a later revision. The root checkout may be stale or dirty. Preserve other work and use an isolated branch/check-out as needed. Do not remove compatibility refs/worktrees used by installed workers.
Read:
- docs/methodology/distributed-ai-performance.md
- docs/architecture/shared-vision-evidence.md
- docs/plans/shared-vision-evidence.md
- docs/architecture/media-workload-contract.md
- docs/architecture/cricket-shared-workload-design.md
- docs/plans/adil-cricket-highlights.md
- docs/plans/cricket-shared-workload-implementation.md
- docs/plans/cricket-shared-workload-checklist.md
Inspect actual current code, existing evidence, previous failures, open/merged PRs and deployment before selecting or replacing a route. Query OpenMemory if available; the prior localhost helper was unavailable, so no memory solution was assumed.

Required research process
Spawn two distinct subagents:
1. Outcome researcher: determine the best way to slice discovery, temporal localization, actor/role attribution, outcome evidence, clip presentation and correction. Research established purpose-built methods and reuse before inventing a pipeline.
2. Independent challenger: receive the original outcome and constraints first, form an alternative framing, then critique the researcher's decomposition. Offer credible outside-the-box alternatives, counterexamples and discriminating experiments.
You own the reconciliation and decision record. State which challenges changed the design, which were rejected with evidence and which remain open. Do not ask the user to reconfirm decisions already stated here.

The user rejected both LLM-first and CPU-first framing. Outcome-led does NOT mean treating every model family equally or running a needless tournament. Detection, pose, tracking and appropriate temporal vision are established, simpler baselines for subjects and movement; these should have been investigated before a general LLM/VLM pipeline. Reuse metadata/transcripts/rules where sufficient. Add VLM/LLM reasoning for specific residual gaps or an evidence-supported simpler route. Model/hardware selection follows the subproblem. Pose, tracking, keyframes, face recognition and embeddings are capabilities, not obligatory stages for every asset.

Compare credible routes on representative held-out examples. Measure time to a usable highlight, review/correction effort, accepted/missed moments, wrong attribution and usable bounds, alongside total time/resource cost. Include ordinary deliveries, silent clips, helmets, camera motion, multiple deliveries, off-camera outcomes and rejected-window audits. Candidate keyframes are presentation frames, not merely codec I-frames. No upstream benchmark proves local cricket accuracy. Record empirical selection separately from implemented/deployed/live-verified status.

Shared-data and operational constraints
Cricket is an action-focused life-stage-action consumer. Reuse successful evidence once per immutable input/profile and only recompute affected dependencies. Keep app/story policies separate from extraction cache keys. Preserve PostgreSQL/OpenLABEL canonical authority, actual native face IDs, existing cricket-2 completion/readback requirements, explicit producer conflict handling and durable corrections. Tracking IDs are not named identity. Existing SQLite ledgers are operational/correction inputs; Parquet/DuckDB and future pgvector are projections/analysis layers.
Carry forward collage component polygons, physical-versus-depicted occurrence scope, reviewed geometry-verified depicts relations, separate captured versus depicted dates/places, and exclusion of collage originals from growing-up chronology. Never give a pictured face its carrier's action/date.
Plan embeddings by compatible versioned space; encoding, ingestion, index building and retrieval are separate. Index tuning must reuse vectors. Implement these capabilities only when justified by the selected outcome and delivery slice.
Preserve the last reported 4 Metal / 3 RTX / CPU 0 allocation until a coordinated, measured trial is admitted. Recheck live inventory/peers; protect existing production. One actuator owner per physical pool. Coordinate before trials or deployment; follow the repository's GitOps, secrets, backup and script requirements. Use mmdc OUTSIDE the sandbox from the first attempt. Entire reviews previously did not run due exhausted org credits; do not call them passed.

Mentoring and feedback coordination
The user authorizes keeping these chats in sync, requesting feedback and reporting material findings. All use hostId "local":
- Mentor: "Identify Adil’s cricket highlights", thread 01a21e26-bfbf-7522-acd5-513faf00800f. Request implementation/deployment authority handoff, existing artifacts, failures, scope and evidence. The mentor supplies context and reviews; it should not predetermine your solution.
- Shared-data reviewer: "Knowledge Index - Find photo summary PR status", thread 01a1f08c-ca6b-7f90-b7cc-f25aed8a9262. Review reuse, identities, corrections, schema/projection boundaries and resource sharing.
- Playbook/architecture owner: "Update scaling playbook for vision", thread 01a22334-71a9-75b1-a461-a7f40301aa39. Send concrete implementation-driven gaps, rejected assumptions, benchmark/quality findings and proposed playbook/architecture/design changes, with source/PR references and cross-consumer impact. Send these when material findings arise and summarize at milestones; do not silently fork shared contracts.

First introduce your ownership to all three chats and get the mentor's current handoff. Continue independent read-only discovery while waiting. Keep one implementation/deployment owner. Produce the research/challenge decision record, run the smallest useful pilot under shared resource rules, implement the selected slices with corrections and independent readback, and maintain evidence-linked progress. Share proposals for contract changes with the playbook owner before treating them as established guidance.
```
