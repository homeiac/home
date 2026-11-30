# Reusing household photo and video evidence for action queries

## Outcome

For a question such as “who held this person?” return the source photo or timed video segment, actor occurrence, action, and ordered recipient or object. Return unresolved sources separately when coverage is incomplete. The answer must survive a rename, respond to corrections, and remain within the viewer's current scope.

## Producer and consumer responsibilities

| Workload | Reads | Persists or returns | Selection boundary |
|---|---|---|---|
| Native face inventory | Authorized Immich assets and visible, nondeleted face records | Asset ID, **face occurrence ID**, native box and coordinate frame, optional person ID | All current occurrences, including unnamed faces. A name or a track is never an occurrence key. |
| Photo body geometry | A version-bound whole preview, pinned person/pose model | Body candidates, usable joints, transforms, input hash and profile | Process each eligible source/profile once, including photos with no native face. Reuse joints after a person rename. |
| Video person and joint tracking | Authorized video ID/version and a chronological decode, or existing timestamped frames | Actual presentation timestamps and timebase, per-frame body/joint observations and versioned track segments | Resume at a partition boundary. Reuse frames/detections before another decode or pose call. Keep missing body/keypoint coverage explicit. |
| Action inference | Existing scene summaries, marked-face captions, reviewed roles, participant decisions, verified face/joint associations, prior group outputs | Source-bound per-occurrence claims, missing slots, explicit withholds and a dependency fingerprint | Only unresolved actors or directed predicates reach Bonsai. Keep all faces visible as possible recipients. Reuse both label orders' agreed results where compatible. |
| Downstream backfill and correlation | Committed evidence partitions and corrected action records | Rebuildable lookup from actor, typed predicate, role, target and time to native sources and coverage gaps | Ask for matching facts first. Inspect absent, changed or ambiguous evidence only when it could change the answer. Never infer nonparticipation from a missing face or a detector miss. |

The photo and video producers have separate owners and may publish partitions concurrently within physical resource budgets. One owner handles a workload across machines. No consumer waits for both producers to finish. A video track without a native identity can answer a motion query; it cannot answer a named-person query on its own. Standing in the same frame does not establish a directed interaction. Store approximate or unknown times explicitly rather than using a seek target as an observed timestamp.

## Shortest path to a result

1. Admit sources by current household owner, library, media type, access, deletion/offline state and source identity. Read existing Immich coordinates without running a face detector.
2. Retrieve saved text and per-face claims by native asset/face ID. Preserve specific objects and explicit roles. A saved actor holding a cup does not imply they held another person. Unambiguous, source-supported claims may be served immediately.
3. Use geometry to answer specific gaps where the coordinate transform and assignment are supported. A raised wrist can support a posture; mouth and wrist positions do not prove singing or applause directed at a person. Preserve anonymous bodies when a face cannot be assigned.
4. For missing actors or person-object roles, run the existing full-scene visual worker on **only those labels and predicates**. Keep two-label-order agreement and record disagreement or abstention. Count complete coverage, partial coverage and explicit withholds separately.
5. Consume newly completed or changed partitions by watermark with idempotent upserts. Invalidate affected role projections on changed source, geometry, face assignment, caption, correction or policy. Keep compatible extraction. At query time bind actor, predicate, target role, target and time independently; for video require supported overlap in the same source and delivery/event interval as appropriate. Expose incomplete coverage instead of silently excluding it.

The action planner is `scripts/knowledge-index/memory-acceptance/action_evidence.py`. `consume_saved_actions.py` exercises the same worker with inference disabled. It commits only fully supported saved-evidence results after readback under the existing job/version fence. Current-access checks, exact source and face IDs and corrections remain in the existing reader. The query index is a projection; durable native media publication uses the existing PostgreSQL/OpenLABEL writer. A private queue completion alone does not prove publication.

## Source changes and provenance

External Immich assets here may use a SHA-1 of a path as their checksum. It identifies the external reference. The source projection also carries the indexed modification time and byte size. These detect many replacements; equal metadata cannot prove equal content. Preserve hashes of the actual retained preview/frame and evidence profile. Use independently confirmed content revisions or byte correspondence for claims about unchanged originals. Retain legacy observations with their recorded provenance. Do not silently upgrade them to byte-verified observations. A face reassignment or correction may invalidate who an observation is about without invalidating the original pixels or joints.

## Completion-time budget

Measure distinct accepted sources with verified stored claims; also report resolved actor and directed-role counts. A cache lookup, retry or rendered row is not a new inference result. Freeze the remaining set and count the actual two-order residual request batches. Split work by number of unresolved labels, image size, and peer load. Evaluate photo and video critical paths independently and include serial I/O, remaining model batches, publication and query catch-up in projected finish time.

At the historical **4.10 useful group photos/min**, an eight-hour model window buys approximately **1,968 equivalent photos**. With 26,596 pending photos on November 29, processing every photo the old way would take approximately 108 hours at that historical rate. A point estimate for the revised path requires its measured residual mix and throughput. Selectivity can deliver a targeted correlation in hours even when full-library unresolved coverage takes longer. Report both outcomes with separate denominators. Keep the established Mac/RTX floors running while testing additional capacity from the highest measured allowance down.

[Shared vision architecture](shared-vision-evidence.md) · [Group workload measurements](../experiments/life-stage-action/science-journal.md) · [Scaling playbook](../methodology/distributed-ai-performance.md)

## Mac concurrency and work distribution

Start each parallel backfill workload at ten workers on real, disjoint remaining work as directed by the operator. Count an existing worker in that workload's total. The photo and video owners coordinate measurement windows on the shared Mac and preserve protected GPU request duty. Decouple local compute from remote source transfer and preview decode. Ten compute workers may consume staged inputs while a bounded fetcher fills the next partition. Report active versus waiting workers, unique outputs and source seconds completed, CPU, memory and queue waits. Step down the trial increment when observed quality, useful throughput or protected peer service suffers. A ten-process launch by itself cannot establish a speedup.

The downstream consumer uses an actor/predicate/role/target/date index. An example parameterized lookup is:

```sh
python3 action_residual_index.py query --root "$READER_ROOT" --index "$ACTION_INDEX" \
  --actor "$NATIVE_PERSON_OR_FACE_ID" --predicate "$ACTION_CODE" \
  --role "$TARGET_ROLE" --target "$TARGET_PERSON_OR_FACE_ID" --limit 20
```

The index consumer is owned in the action-residual-backfill worktree. It can checkpoint an unresolved selection without dispatch. Native face IDs answer *which recorded face*; a person's native ID groups their occurrences. Actor and target roles require supporting evidence on the same source. The video consumer can also query anonymous joint motion at observed timestamps, preserving its different coverage and identity guarantees.
