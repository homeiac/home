# Indexed-pose action classification: end-to-end slice

User-authorized scope: use existing indexed poses, source time, person links and
available context. Daft is optional. Do not decode video or rerun face/pose
extraction. Keep native indexing, workers and claims untouched.

## Deliverables and acceptance

1. **Are prepared inputs sufficient?** Record the actual landmark schema,
   coordinate system, confidence/missingness, per-track continuity, time mapping,
   available identity/context links and the selected classifier input contract.
   Preserve unsupported identity/context as unknown; map only documented joints.
   A successful tensor shape is operational compatibility, not proof of accuracy.
2. **Is classification reasonably accurate?** Freeze development/test membership
   and expected labels before running the final test. Include cricket bowling,
   batting strokes and confusing/non-cricket negatives where supported labels
   exist. Report all attempted examples, abstentions, confusion, accuracy and
   sample limitations. Do not equate a completed inference with correct semantics.
3. **Identify training and test sets.** Pin pretrained checkpoint/source/config/
   label map and documented training split. No local model training is planned.
   Keep local development and held-out tests separate by source video; exclude
   overlapping windows/duplicates across splits. Distinguish published test
   results from validation of our household MediaPipe-derived inputs.

## Implementation sequence

- Inspect existing PostgreSQL observations, identity/context authorities and a
  known cricket cohort. Save read-only contract evidence.
- Evaluate existing model/framework contracts before custom implementation.
  Strong candidate: MMAction2 PoseC3D UCF101 skeleton checkpoint, whose inputs are
  COCO-17 2D pose sequences and whose labels include CricketBowling/CricketShot.
  Probe actual installation/preprocessing before selecting it. Assess native
  SQL/NumPy/MMAction2 transforms versus forcing a Daft execution dependency.
- Freeze a reproducible input dataset and a server-owned finite run. Use existing
  PostgreSQL/credential routes, a pinned isolated GPU runtime and upstream model
  preprocessing. Face IDs are attribution metadata, never a motion-class label.
- Run actual CUDA classification, retain window/source-time bounds and input/model
  hashes, persist experimental predictions through the existing media authority
  where applicable, and independently read them back. A classifier window is
  not automatically a precise action boundary or proof of bat-ball contact.
- Test wrong-source, mixed-track, missing-joint, replay and split-leakage cases.
  Obtain independent implementation/evaluation review during the work. Retain
  producer and independent-review evidence separately, then report the three
  deliverables with honest pass/fail/unknown findings.

Long-running preparation/build/inference/coordination must be server-owned.
The Mac is optional and must not become the coordinator. Persistent setup is IaC.

## Implemented selection

The framework gate selected the existing PG/Python preparation path plus the
installed Ollama structured classifier. MMAction2 was evaluated but not installed
for this context-input experiment. No new model service, scheduler or distributed
framework was added. The initial freeze contains 12 existing source videos, six
development and six test, with all membership/content hashes retained before
inference. No local weight training takes place. Whole-video machine captions
provide weak sampling strata, not independent per-track/time truth. The slice
therefore measures operational sufficiency and context sensitivity while leaving
true semantic accuracy unestablished until independent reference labels exist.

The original implementation sequence above records the intended research; actual
selection and runtime qualification are in the framework record and model-impact
addendum. Native accepted action tables and the existing index are unchanged.

## User refinement: actor windows use the existing OpenLABEL actions

The next slice uses the existing shared OpenLABEL action concepts and stable
occurrence/actor relations, rather than the prototype's four cricket-only output
strings. Reuse the existing `openlabel_album` validator/revision writer and
versioned vocabulary contracts. General actions and domain extensions share this
contract. Existing cricket code already adapts into that shared writer.

Each actor window is a source-version/track/time/evidence package. Its reference
annotations and candidate predictions link to existing action concept codes and
vocabulary releases. Preserve separate action occurrence IDs, participant roles,
source-time intervals, evidence references and review status. Allow multiple,
overlapping actions; do not force one exclusive class per window. Confirmed face
identity is an optional actor attribution, not a prerequisite for anonymous motion
classification. Unknown identity, uncertain action and missing time bounds remain
explicit and independent.

Reuse reviewed annotations only at their supported source/actor/time scope.
Untimed photo or whole-video annotations do not become precise per-track window
truth by association. Keep reference annotation revisions separate from model
predictions so training and evaluation remain reproducible. Existing concept
meanings must stay intact: `CRK.ACT.001` describes playing as the batter; it does
not itself assert a bat swing or ball contact. Missing concepts go through the
existing vocabulary extension/version process rather than a private classifier
label list or recycled code.

This refinement requires no reindexing or renewed face/pose extraction. The
existing draft remains a failed baseline experiment; this section specifies the
next adapter/input work, not a claim of implemented general action recognition.
