# Shared vision evidence delivery plan

Date: 2026-11-28 (America/Los_Angeles). Status: design only; all implementation
gates below remain open. This expands the shared playbook for life-stage-action,
cricket and pet consumers. It does not replace existing runtime ownership or claim
that historical backfills have these new features.

[Architecture and tool choices](../architecture/shared-vision-evidence.md) ·
[Scaling playbook](../methodology/distributed-ai-performance.md) ·
[Cricket integration checklist](cricket-shared-workload-checklist.md)

## Small implementation slices

Begin with **V00: outcome research and independent challenge**. A research agent
compares problem decompositions and evidence routes; a separate agent independently
frames the original request and challenges the recommendation. The owning agent
records responses, changed assumptions and discriminating experiments before
selecting methods. Compare outcome quality and correction effort, not only model
speed. No hardware/model family is a default. The draft V01–V07 capabilities below
are available slices; V00 may omit, reorder or replace them with a justified design.
Use established task-specific methods as baselines: detection/pose/tracking for
subjects and movement, existing metadata or transcripts for facts already present.
Compare a different model family when it addresses a real gap or plausible outcome
advantage; no equal-time tournament across all methods is required.

Use V01–V07 as planning identifiers, not GitHub PR numbers. Keep each slice behind
its own capability flag. Preserve live ledgers, corrections and publication paths;
back up and restore-test state before schema migration. Record actual source/PR,
local tests, deployment and independent live readback separately for each slice.

| Slice | Deliverable | Required acceptance evidence |
| --- | --- | --- |
| V01 | Minimal shared asset/moment/evidence/correction contract and existing-result adapters | Two apps reuse a moment and compatible evidence; missing work deduplicates; crash/retry and expired lease are fenced; owner scopes isolated |
| V02 | Selected decode/detection/frame selection adapters, if justified by V00 | Accurate orientation/PTS on variable-rate video; full-duration coverage, quiet-window audit, children/helmet/pet recall and interrupted resume |
| V03 | Pose, motion, tracking and face/body association | Still-photo posture, missing joints, camera pans, cuts/crossings, ambiguous face links; no track ID promoted into a native person/face ID |
| V04 | Shared life-stage/cricket/pet interpretations | Shared evidence preserves component/depiction scope; date/name/policy corrections refresh dependents; collage chronology, depicts geometry, correction and producer-conflict checks pass |
| V05 | Embedding registry and checkpointed pgvector ingestion | Exact-space compatibility, bounded batches, valid vector dimensions/values, retry deduplication, access/deletion propagation, no encoding during an index rebuild |
| V06 | Hybrid retrieval and repeatable what-if views | Live joins hydrate current facts; historical runs pin facts but enforce current access; promotion checks newer corrections |
| V07 | CPU/GPU and database scaling profiles | Matched quality/coverage trials, peer budgets, combined finish-time improvement, ANN recall/latency comparison, rollback and independent readback |

For this candidate decomposition, V02 depends on V01. V03 builds on V02; V04 can first reuse existing compatible
evidence while V03 is incomplete. V05 depends on V01 and selected artifacts, not on
completed cricket outcomes. V06 uses V04/V05. V07 qualifies each implemented stage
before capacity promotion; it is not permission to deploy all stages together.

## Evaluation cohorts and accounting

Evaluate the simplest established baseline that fits each outcome, then compare
credible alternatives for unresolved gaps. Options include existing retrieval/contact
sheets, speech/rules, temporal vision and targeted multimodal analysis. Include whole-clip reuse
for short phone recordings and interval spotting for continuous recordings. Measure
time to first useful clip, total review/correction effort, accepted/missed moments,
attribution and boundary edits. Add stages only when ablation shows useful marginal
gain; shared subject matter does not require the same inference sequence.

Freeze a private mixed cohort: still photos, long uncut videos, variable-frame-rate
clips, crowded/occluded people, young children, helmets, motion blur, silent cricket,
ordinary deliveries, known highlights, similar-looking dogs, cats and no-animal
negatives. Keep training/reference galleries separate from holdouts. Sample windows
the cheap selector rejected; reporting only selected keyframes conceals misses.

For each selected stage, record applicable diagnostics: detector recall, pose coverage/visibility, track ID switches,
face-to-body errors, individual-pet false matches/unknown rejection, action recall,
keyframe coverage and final actor/action correctness. “No result” and failures stay
in denominators. Classification confidence thresholds require calibration on these
tasks; do not transfer the pet threshold to human recognition or cricket.

Measure CPU seconds/source minute (photos separately), wall time, peak memory,
bytes decoded/transferred, reusable-artifact hit rate, newly computed evidence,
expensive calls avoided and verified app output. Count shared extraction once;
different apps can each publish a new interpretation without pretending they each
performed new inference. Preserve production versus evaluation counters and the
existing OpenLABEL publication/readback gate.

## Component and depiction acceptance

V04 acceptance also preserves the existing photo ontology on collages, printed
photos and screens. Use fixtures with a collage spanning several years, a person
holding a photo of another person and a video-call participant. Verify parent/panel
polygons and stable occurrence scope survive reuse; collage originals remain excluded
from the growing-up chronology; component/depiction dates and places remain distinct
from carrier capture/file metadata, including unknown dates. Require reviewed,
geometry-verified `depicts` relations, reject overlap-only associations, and ensure
the holder's action is not assigned to a depicted face. Correcting a component date
or depiction relation must update affected life-stage/search views without rerunning
unchanged pixel extraction. These preserve existing contracts, not new model stages.

## Pet migration and individual identity

First adapt the existing Waffles YOLO/CLIP/classifier outputs to the common manifest;
do not replace its classifier merely to introduce sharing. Capture per-crop vectors
with exact preprocessing/model identity if the runtime exposes them. If old vectors
were not retained, record a bounded one-time extraction gap rather than inventing
cache hits. Preserve native assignments, reviewed recovery and owner confirmations.

Evaluate optional DINOv2/MegaDescriptor or new reference galleries in shadow mode.
Include multiple animals per photo, clipped bodies, similar dogs and unknown pets;
whole-image similarity can match backgrounds instead of the animal. Gallery updates
can rerun classification on retained compatible crop vectors. Changed detector/crop
or encoder requires only its dependency subtree. A human pose model does not supply
animal joints; animal posture is a separate later profile if a story use case needs it.

The pet runbook records shutdown after the historical work. Adoption needs an
explicit resumption decision under that workload's operating policy; this design
does not restart workers, enable scans or change prior cloud-sharing scope.

## Completion checklist

Each conditional capability below closes as implemented and verified, or as
deferred/rejected with its V00 rationale, evidence and revisit trigger. Do not force
pose, tracking or embeddings into a workload merely to check a box. Future pgvector
capability planning remains in scope even if no current query justifies deployment.
Outcome quality, access, durable corrections and canonical publication gates remain
mandatory for every selected route. Outcome metrics apply to every candidate;
stage diagnostics apply only to stages it uses.

- [x] V00 research/challenge: two distinct agents supplied alternative decompositions; responses are recorded in the architecture.
- [ ] V00 selection: representative comparisons support chosen methods; no winning production approach is claimed yet.
- [ ] V01: immutable evidence cache and cross-app deduplication implemented and verified.
- [ ] V02: selected detection/keyframe approach compared to alternative outcome-solving paths.
- [ ] V03: photo pose and video motion/tracking evidence verified without identity invention.
- [ ] V04: life-stage, cricket and pet consumers reuse evidence with correction precedence.
- [ ] V05: encoder versions inventoried and pgvector ingestion/readback demonstrated.
- [ ] V06: exact hybrid search and saved what-if runs pass access, freshness and deletion checks.
- [ ] V07: accepted CPU/GPU profiles and future database tuning receipts recorded separately.

For pgvector, retain an exact-search baseline, frozen queries and separate human
relevance labels. Compare ANN profiles at representative sizes/selectivities while
encoding, publication and interactive search run together. Adopt only when the
declared retrieval quality, latency, freshness and peer budgets pass; a faster index
with missing owner-filtered results fails. Preserve an old read generation for
rollback and prove index-only rebuilds issue zero image-encoding requests.

For compute placement, follow the existing maximum-first bounded experiment,
reverse repeats and 5% selection rule after inventory/peer reservations. Freeze one
model/extraction profile within each capacity sweep. A model change gets its own
quality comparison before concurrency tuning. Add ready work only when downstream
storage/publication can keep up; GPU availability cannot bypass peer leases.
