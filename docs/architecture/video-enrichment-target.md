# Video enrichment: target design

**Status: intended design, pushed before implementation.** These diagrams describe
the system we will build. They do not claim the database migration or simplified
publish path is already deployed. The first implementation remains a four-video
thin slice; general scaling follows a separate end-to-end check.

## What the system will do

Start with the existing video and its saved ingest data. Read saved frames, reuse
or produce body poses, follow each person, make clips, and use MMAction2 to suggest
actions when suitable outputs are available. Gather existing descriptions,
transcripts, location, face records, and other useful context. Describe each clip,
decide whether extra detail is needed, and add a supported specialist result.
Cricket detail is additional to the general description.

Missing or uncertain action labels do not prevent a useful general description.
Optional roles are added only when the supplied evidence makes them clear. Face
visibility, a face-record link, and a confirmed person identity remain different
claims. A transcript without speaker attribution does not identify who spoke.

The database owns video/chunk relationships. A result for the wrong video or
chunk must fail inside the write transaction. A successful commit is success;
the normal publish path does not repeat the save, recompute enrichment, rehash
all files, or perform a second verification read.

## Diagram guide

The four core C4 views are context, containers, components, and code. The three
supporting views are landscape, dynamic, and deployment. All seven are included
below, together with the ER diagram. The views use Mermaid with explicit boundary
and technology labels rather than depending on a particular C4 renderer. This
follows the [C4 diagram taxonomy](https://c4model.com/diagrams).

### System landscape

![Target system landscape](diagrams/video-enrichment/landscape.svg)

[Editable diagram](diagrams/video-enrichment/landscape.mmd)

### C4 level 1: system context

![Target system context](diagrams/video-enrichment/context.svg)

[Editable diagram](diagrams/video-enrichment/context.mmd)

### C4 level 2: containers

“Container” here means a runnable application or data store, not necessarily a
Docker container. The server owns durable jobs and database writes. The Mac is a
worker. The model provider receives only the evidence selected for its request.

![Target containers](diagrams/video-enrichment/containers.svg)

[Editable diagram](diagrams/video-enrichment/containers.mmd)

### C4 level 3: components

Context gathering can read outputs from the baseline stages. The arrows express
dependencies, not a requirement to run every box serially. Reusing an output does
not mean a newly performed source check or read is itself “reused.”

![Target components](diagrams/video-enrichment/components.svg)

[Editable diagram](diagrams/video-enrichment/components.mmd)

### C4 level 4: code responsibilities

These names define the intended interfaces. The write preparer accepts typed IDs
from the claimed job; it does not derive ownership from model-generated text.
The repository performs the constrained transaction. The query service reads
database rows and joins their IDs, without opening evidence files on each query.

![Target code responsibilities](diagrams/video-enrichment/code.svg)

[Editable diagram](diagrams/video-enrichment/code.mmd)

### Dynamic view: publish and uncertain connection recovery

The request has a stable operation ID. Only a retry or an uncertain commit outcome
needs an operation lookup. A normal successful write returns after commit. An
identical retry returns the stored outcome; the same operation ID with different
content is a conflict, not an overwrite.

![Target publication sequence](diagrams/video-enrichment/dynamic.svg)

[Editable diagram](diagrams/video-enrichment/dynamic.mmd)

### Deployment view

This is a logical target placement using the existing private infrastructure.
It does not allocate additional capacity, move existing workloads, or promise
that a model runs inside the homelab. Browser access remains through Traefik.

![Target deployment](diagrams/video-enrichment/deployment.svg)

[Editable diagram](diagrams/video-enrichment/deployment.mmd)

## ER diagram: existing data plus enrichment

![Target video and chunk relationships](diagrams/video-enrichment/entities.svg)

[Editable diagram](diagrams/video-enrichment/entities.mmd)

Names in the ER diagram are logical names. The following mapping prevents a
second video library or competing result store from being introduced.

| Logical entity | Intended physical home | Purpose |
| --- | --- | --- |
| Video | Existing `household_video_index.partition_data`; `asset` is the video ID | Existing video identity, not a newly assigned identity |
| VideoVersion | `household_video_action_evaluation.video_versions` | Immutable source/evidence version for enrichment history |
| Chunk | `household_video_action_evaluation.video_chunks` | Stable clip identity, source time range, and clipping profile |
| Run | Existing `model_runs`, with `household_video_action_evaluation.enrichment_runs` keyed to its existing primary key | Operation ID, typed ownership, version, and commit outcome |
| Result | Existing `model_results`, with `household_video_action_evaluation.enrichment_result_keys` keyed to its existing composite primary key | One whole-video or chunk result, independently addressable |
| ContextReference | `household_video_action_evaluation.context_references` | References existing input records; does not duplicate their media |
| ResultContext | `household_video_action_evaluation.result_context` | Links a result to the existing context it used |
| ResultDependency | `household_video_action_evaluation.result_dependencies` | Links new enrichment to previous generic or specialist results |

### Keys and ownership rules

1. **Video ID is the existing primary key.** `VideoVersion.video_id` references
   it. No new video ID is minted for an enrichment run.
2. **Version ID is a primary key.** A unique key on video ID, source content hash,
   and evidence version prevents duplicate version registrations. Historical
   versions remain valid history when the current source changes.
3. **Chunk ID is a primary key.** Each chunk references exactly one video version.
   IDs are generated from the source version, clipping profile, and exact source
   time bounds and sampling revision. A changed boundary or profile creates a different chunk.
   Labels such as `clip-01` are display labels, not global IDs.
   Saved witness ranges use closed bounds. A single sampled instant is explicitly
   a `sample_point`, not a positive-duration clip. Rational times use a canonical
   common denominator, so equivalent representations cannot create duplicate IDs.
4. **Run ID is the stable operation key.** The run references its video version.
   The worker receives this identity from the server-owned job. The model cannot
   choose another video, chunk, or producer through its response.
5. **Result ownership uses composite foreign keys.** A result references both its
   run and its chunk using the same video and version columns. Separate foreign
   keys on video ID and chunk ID alone would allow a valid chunk from the wrong
   video; the composite relationship prevents that.
6. **Whole-video results have no chunk ID.** They still require the video-version
   and run foreign keys. A scope check requires a chunk ID for chunk results and
   forbids one for whole-video results. Separate unique indexes prevent duplicate
   whole-video and chunk results for the same operation and producer.
7. **Results preserve the existing result key.** `(run, model, window_id)` remains
   addressable while `video_id`, `version_id`, `chunk_id`, and `scope_kind` become
   typed constrained columns in the ownership attachment. New chunk rows use the chunk ID as `window_id`;
   whole-video rows use a reserved whole-video scope. Compatibility readers can
   assemble the previous video-with-chunks response from these rows.
8. **Context and predecessor links enforce the same video/version.** Relationship
   tables include the owner columns in their foreign keys. A referenced face or
   transcript from another video cannot silently become this video's evidence.
9. **Delete behavior is restrictive.** Results and inputs are not silently deleted
   by cascading a video delete. Explicit retention/deletion workflows must handle
   dependencies. Source-version updates do not mutate historical version rows.
10. **Legacy rows keep their existing keys.** The four known parent bundles gain
    typed attachments; other legacy rows are not assigned guessed ownership.
    A deferred database constraint requires ownership for every `linked_*` result
    before commit and prevents removing its attachment while the result exists.
    Version ownership is immutable. A specialist link checks the original owner
    in the database and prevents a later parent update from changing that owner.

PostgreSQL primary, unique, not-null, check, and foreign-key constraints enforce
these structural rules; composite keys express cross-table ownership. See
[PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html).
These rules enforce identity and relationships, not whether an AI description is
factually correct.

### How existing context stays linked

| Existing data | Link retained by enrichment | Meaning preserved |
| --- | --- | --- |
| Saved frames | Existing video/sample ID, source time, digest and location | Which exact saved samples supported the result |
| Poses and tracks | Existing observation/track IDs and producer profile | Video-local candidates; not confirmed person identities |
| Key-frame and video descriptions | Existing ingest record or result key | Previous model output, not independent ground truth |
| Audio transcript | Existing transcript record, segment times and authority | Speaker association remains unknown without evidence |
| Location and capture metadata | Existing source record and provenance | Saved metadata versus human-provided context stay distinct |
| Native face records | Real native record IDs and source/sample binding | Candidate association versus confirmed identity stay distinct |
| Human corrections | Source-bound correction record | Human-provided context is not model discovery |
| Cricket or another specialist | Existing result key, profile and covered times | Additional detail; generic output remains independently saved |

A foreign key cannot reference a file or a row in a different database. For those
inputs, the server registers a context-reference row containing the external
record ID, authority, version, location and available digest. Result links then
reference that registered row. This does not upgrade a path/size match into exact
content proof. Records already in the same PostgreSQL database use native keys
where available. Optional missing data remains explicitly unavailable.

### The write path

The server prepares the write from the job's registered video/version/chunk IDs.
It checks the response shape and binds evidence references once. It opens one
transaction, checks/locks the current source row for the short admission interval,
inserts the run and its result/context/dependency rows, and commits. Foreign keys
reject mismatched ownership before any of those rows become visible. A failed
statement rolls the transaction back.

Current-source admission and historical ownership are different. The version
foreign keys preserve history; a single current-source predicate in the write
transaction prevents admitting a result for a version that changed before the
write. Later source changes make a result historical, not corrupt. A normal read
uses a database join to report current or historical status.

The transaction must not rerun model inference, recompute the enrichment decision,
rehash an entire media bundle, or read the result back after commit. Evidence-file
transfer, when needed for a new input, is its own operation outside the database
transaction. Already registered evidence is referenced by ID.

### Timing and status

The graph keeps pose estimation, person tracking, clip construction and MMAction2
action modeling visible alongside context, generic, decision, specialist and save
steps. States describe the work: source **verified**, reads **completed**, model
outputs **produced** or **reused**, optional work **skipped** or **unavailable**.

Real spans separate request/transport time, write preparation, database connection,
transaction/commit and response. Child spans cover actual work only. A persistent
server publisher reuses its database connections; worker calls do not launch a
fresh SSH/Python verification routine for each result. Queries are database reads.
Retries are visible as retries, not extra completed videos.

### Migration and finite acceptance

The documentation is pushed before any schema changes. Implementation then adds
version/chunk keys and typed attachments to the existing index, links the four
saved examples, and verifies constraints before selecting the new writer. Old
immutable receipts remain history; normalization adds relational rows and links
without rerunning their models. Legacy callers remain supported during migration;
the strict writer must reject missing ownership, with no nullable legacy bypass.
No blanket update of the running 633-video campaign is part of this finite step.

Acceptance requires real PostgreSQL checks: wrong video/chunk/version combinations
fail; a partial write rolls back; duplicate retries do not create another result;
the same operation ID with changed content fails; a lost commit acknowledgement
can be resolved by a lookup and, when needed, the same operation retry; ordinary reads need no evidence-file access; generic
and specialist rows remain additive; and the four examples are queryable through
their video/chunk IDs. Capture actual prepare, transaction and transport durations
separately. General scaling remains off until this path is verified end to end.

An absent recovery lookup does not prove an in-flight transaction failed. Retrying
the same operation waits on its unique key, then compares the complete request
digest, including context and predecessor links. It never creates a new operation
ID to resolve an uncertain commit.
