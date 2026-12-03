# Indexed-context action slice

This finite evaluation leaves the native index, outbox, claims and workers alone.
It reads existing PostgreSQL observations and their source-bound joint manifests;
it does not read image pixels, decode media, reindex, or extract faces/poses.

The three input modes are pose/time, existing whole-video machine context, and
both. One existing anonymous track is proposed from supported observations and
wrist motion. This is a motion proposal, not a verified cricket actor or action
boundary. Low-confidence joints stay missing. Original observation IDs and PTS
are retained alongside normalized coordinates. Face identity is unresolved.

The installed Qwen3 model executes through the existing Ollama GPU service. The
finite controller and durable state live on Piglet; closing the Mac cannot stop
it. Daft is not needed for this finite input sufficiency experiment.

Run from the repository using the existing mise Python environment:

```sh
python -m unittest discover -s scripts/photos/action-slice -p 'test_*.py' -v
python scripts/photos/action-slice/start.py --freeze-only
python scripts/photos/action-slice/status.py --receipt /private/tmp/action-slice-run-start.json
python scripts/photos/action-slice/start.py --dataset /var/lib/household-video/coordinator-v1/action-slice/datasets/DIGEST.json
python scripts/photos/action-slice/verify_run.py --receipt /private/tmp/action-slice-run-start.json --output /private/tmp/action-evaluation.json
```

Preparation uses the existing native host transport and PostgreSQL service;
credentials remain on the server. Results are experimental JSON in
`household_video_action_evaluation.datasets` and `.predictions`, never canonical
accepted actions. Each prediction has immutable raw response, request/model/input
and executed source pins, source-time mapping, GPU residency, and PG readback.
Replaying the exact release/request reuses receipts rather than rerunning models.

No local model weights are trained. Development/test sources are frozen before
inference and disjoint by exact source content SHA. Near-duplicate or recut media
are not proven disjoint. The pretrained model's exact training membership is
unknown. The current references are explicitly **machine-caption keyword
proxies**, including static/ambiguous captions; these are sampling strata and
weak agreement signals, not independently verified action labels. No score from
these proxies establishes true action accuracy, actor identity, ball contact,
or exact action intervals. A successful JSON response only passes the output
contract. Review raw reasons for unsupported semantic claims.

The reports preserve all selected weak/missing-pose cases and errors. They do
not quietly filter the denominator after inference. Current evidence cannot
certify bowling coverage, named-person attribution, or reasonably accurate
per-person action recognition. Any independent labels must refer to these exact
source/track/time windows; do not relabel after seeing model outcomes and call
the same sources an untouched test set.

For the first actual run, see `docs/reviews/indexed-action-slice-result.json` and
`indexed-action-slice-sets.json`. All 36 PG result receipts were read back; 26
retain complete raw model responses and ten retain validation-error evidence.
The initial runner lost the rejected raw content; the successor fixes that and
keeps the historical limitation explicit. Qualification of the same frozen inputs
verified all twelve current native source/time/track bindings with zero model
calls. A fresh PG connection read back the qualification report too.

Use `--qualify-only --dataset PATH` to validate retained frozen inputs without
inference. Exact replay retains a failed attempt as failed and labels reused
receipts; an explicitly requested retry uses `--attempt DISTINCT_NAME`, preserving
all old evidence. Do not describe replay as fresh inference or silently retry.

This baseline is unsuitable: all 24 pose-bearing outputs said bowling, even for a
single-pose window, and ten context-only outputs failed the timing contract.
Those findings do not establish that the existing index lacks usable information;
they establish that this packaging/model has not solved the requested task.
