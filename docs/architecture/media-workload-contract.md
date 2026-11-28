# Media workload contract

## Shared evidence and app interpretations

The [shared vision design](shared-vision-evidence.md) extends this contract with
reusable detections, joints, tracks, selected frames and embeddings. Evidence
manifests identify source bytes, geometry/time transforms, model/profile versions
and dependencies. A body detection or track is a valid observed object without a
named identity; it is never a fabricated native face UUID.

Applications request shared evidence, then propose life-stage/action, cricket or
pet interpretations. App policies, prompts, what-if snapshots and corrections are
versioned separately from extraction. PostgreSQL scene revisions retain canonical
annotation authority; pgvector and Parquet/DuckDB are derived retrieval/analysis
layers. Similarity or a narrative cannot override a reviewed identity or action.

The [durable media storage design](media-evidence-storage.md) requires exact
retained keyframe inputs, immutable reusable pose/track results and typed action/
geometry/time projections. Native archived frame/face bindings are retention roots;
cache cleanup must not delete and recreate their identities. Query projections
remain derived from verified revisions, with current access/corrections, explicit
coverage and zero query-time model calls. Schema/format validation and storage
availability supplement the publication gate; they do not replace it.

Timed visual/audio occurrences share typed, versioned attribute assertions with
source evidence, units, participant roles, temporal scope, uncertainty and effective
corrections. Audio segments retain source sample/PTS mapping, channels, transcript/
diarization provenance and overlapping speakers. Acoustic measures, perceived tone
and sound-event labels are separate assertions. Named identity and action/outcome
attribution require their own supported links. Existing formats are adapters to the
same authority; introducing attributes requires schema/vocabulary/binder/readback
coverage rather than a parallel untyped label store.

This is a proposed extension. New object/pose/track/relation types require a
versioned vocabulary/schema/binder update and independent readback before canonical
publication. Existing `cricket-2` native-detection completion requirements remain
in force; an absent face is not a fabricated one, and a proposed detector-only
path cannot claim the existing face-complete receipt. Multi-producer composition
must preserve prior occurrences and corrections through the shared writer; until
implemented, retain the existing conflict gate.

## Publication and readback

```mermaid
C4Container
    Container(adapter, "Producer adapter", "Cricket, Knowledge Index or Waffles", "Merges evidence with accepted edits")
    Container(writer, "Scene writer", "ASAM OpenLABEL 1.0.0", "Validates a complete scene")
    ContainerDb(pg, "Scene revisions", "PostgreSQL", "Append-only album and asset revisions")
    Container(check, "Readback checker", "workload.py verify-media", "Resolves a typed observation in a saved revision")
    Rel(adapter, writer, "Sends composed scene")
    Rel(writer, pg, "Appends changed revision")
    Rel(adapter, check, "Supplies private run manifest")
    Rel(pg, check, "Independent scene export")
    UpdateLayoutConfig($c4ShapeInRow="2")
```

| What is being identified? | Key |
|---|---|
| Producer execution | OTel `service.name` and `workload.run.id` match manifest `workload` and `run_id` |
| Saved scene | `album`, `asset`, `revision`, `digest` |
| Occurrence | `collection`, `uid` within the scene |
| Meaning and evidence | `vocabulary_release`, private `evidence_ref`, workload-specific review |

OpenLABEL describes objects, actions, contexts and typed relations. Marken supplies the stable annotation identity and revision-history pattern. Correcting who batted keeps the action occurrence ID and appends a scene revision with the corrected participant. Preserve other producers’ accepted observations on that asset. A structural readback verifies the saved occurrence; the quality review verifies who batted. [Schema](../../schemas/media-observation-reference.schema.json) · [Repo ontology and writer design](https://github.com/homeiac/home/blob/7256a36a9faed4cb0da4fe00b3ebcc09098eb1cc/docs/architecture/photo-memory-ontology.md)

**Cricket publication.** The adapter validates effective events and native face checkpoints using the shared life-stage binder, validator and PostgreSQL writer. It refuses to overwrite another producer’s scene. Preserve the native face ID independently of person identity, sampled-frame pixels and exact source seconds. An ungrounded actor remains withheld; pending detection stays pending. Local validation and PostgreSQL publication are separate operations. [Cricket adapter and validation commands](../runbooks/cricket-highlights.md#openlabel-publication-adapter)

## Workload-neutral evidence boundary

The [shared adapter contract](../reference/workload-adapter-contract.md) reuses this
media checker; it does not replace native face IDs, stable occurrences, corrections
or PostgreSQL scene authority. Queue checkpoints and benchmark responses are not
canonical annotation readback. The generic native-output route rejects OpenLABEL
scenes and cannot be used as a weaker media verifier. Nonmedia adapters retain
their own schemas/stores; performance receipts and derived search/UI projections
remain evidence/projections, not another canonical content store.

Capacity finish-time accounting is a separate source-unit join. A count of scene
revisions cannot prove new reviewed source minutes or new unique faces. Missing
that accounting bridge keeps capacity review on hold even when scene validation
and peer budgets pass. No new media publication is performed by the shared tools.
