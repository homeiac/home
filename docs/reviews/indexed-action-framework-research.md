# Indexed action/context thin slice: framework evaluation

Retrieved 2026-12-03, before implementing the preparation/classification adapter.
Scope: fixed existing index → prepared structured context → learned classifier →
experimental timed PostgreSQL records and frozen development/test evaluation.
No reindex, video decode, face/pose extraction, native claim change or model training.

Capability searches performed:

- `site.mmaction2.readthedocs.io skeleton action recognition pretrained NTU UCF101 PoseC3D keypoint`
- `site.github.com open-mmlab mmaction2 skeleton ucf101 pretrained posec3d`
- Official Ollama structured-output/runtime documentation; Qwen3.5 model card.
- Native PG observation/schema, source manifests, existing context and model inventory.

Primary sources read:

- https://github.com/open-mmlab/mmaction2/tree/main/configs/skeleton/posec3d
- https://raw.githubusercontent.com/open-mmlab/mmaction2/main/configs/skeleton/posec3d/slowonly_kinetics400-pretrained-r50_8xb16-u48-120e_ucf101-split1-keypoint.py
- https://raw.githubusercontent.com/open-mmlab/mmaction2/main/tools/data/skeleton/README.md
- https://docs.ollama.com/capabilities/structured-outputs
- https://docs.ollama.com/api/ps
- https://huggingface.co/Qwen/Qwen3.5-4B
- https://huggingface.co/docs/transformers/model_doc/videomae
- https://docs.daft.ai/en/stable/connectors/postgres/

MMAction2 PoseC3D is an established skeleton classifier. Its UCF101 configuration
uses COCO-17 heatmaps, 48 sampled frames and a 101-class head; its input pipeline
does not accept arbitrary indexed textual context or person identity. Existing
MediaPipe observations have 39 rows × 5 columns, so a taxonomy/score/domain adapter
and a new Torch runtime would be needed. It remains a relevant pose-only baseline,
not a proven contextual classifier for these records. VideoMAE takes pixel inputs,
outside the user's indexed-record-only boundary.

Ollama accepts structured text and an explicit output JSON schema. The installed
Qwen3.5:4b model is a general learned classifier candidate; native tags returned
digest 2a654d98e6fba55d452b7043684e9b57a947e393bbffa62485a7aac05ee4eefd.
No model download/training is required. A server-owned schema/GPU capability probe
was started separately from the accuracy test. JSON-schema compliance is not
semantic accuracy, and the evaluation must be allowed to fail.

Native read-only discovery: photo_enrichment.household_video_index exposes
source-bound observations with time/PTS/track/binding/landmarks. Existing
catalog.media_summaries contains video captions with model provenance. Frame
metadata in old PG baseline rows can be observed-samples-only. Native source
profiles/manifests, not SQL column names alone, define coordinate semantics.
Public faces contains asset-level face labels but no verified body-track/time
join was established. Never convert such labels into actor identity.

Decision: select existing PostgreSQL + installed Ollama structured inference,
using thin Python preparation/validation and server-owned systemd execution.
Compare identical frozen source cohorts across pose/time, context-only and
pose-plus-context packages. Daft is not needed to establish sufficiency/accuracy
for this finite slice; keep its running services unchanged. Revisit distributed
execution after measured scale warrants it. Do not build another scheduler,
model runtime, storage authority or hard-coded bowling detector.

Training/evaluation: no local fine-tuning. Identify the exact installed model and
disclose that its full pretraining corpus is not enumerated by the model card.
Freeze local development/test sources before classification; source-content
duplicates cannot cross splits. Existing machine captions are context or weak
references, never independent human ground truth. Report agreement with such
references separately from actual action accuracy. Obtain independent review of
the frozen evaluation rubric and labels during implementation.

Costs/maintenance: native PG/stdlib preparation reuses current source identity and
service credentials. Existing Ollama avoids a new GPU image/runtime; retain model
digest, request/response and GPU residency. MMAction2 would add versioned mapping
and model dependencies without solving the selected text-context experiment;
retain it for a later pose-specialist comparison if this slice demonstrates need.
