"""Read a particular retained-frame trace from Tempo and time its stage spans."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import subprocess


def main() -> None:
    """Require actual OTLP parentage and print timings without frame IDs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace_id')
    args = parser.parse_args()
    trace_id = args.trace_id
    if not re.fullmatch('[0-9a-f]{32}',trace_id):
        parser.error('trace_id must be 32 lowercase hexadecimal characters')
    route = '/api/v1/namespaces/monitoring/services/http:photo-tempo:3200/proxy/api/traces/'+trace_id
    value = json.loads(subprocess.check_output(
        ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s',
         'get','--raw',route],text=True,timeout=30))
    spans = [span for batch in value.get('batches',value.get('resourceSpans',[]))
             for scope in batch.get('scopeSpans',batch.get('instrumentationLibrarySpans',[]))
             for span in scope['spans']]
    roots = [span for span in spans if span['name']=='face.backfill_batch']
    if len(roots)!=1:
        raise ValueError('expected_one_retained_frame_batch')
    root, = roots
    by_id = {span['spanId']:span for span in spans}
    for span in spans:
        if span is not root and span.get('parentSpanId') not in by_id:
            raise ValueError('stage_parent_missing_from_tempo')
    stages = defaultdict(lambda:{'calls':0,'seconds':0.0})
    for span in spans:
        name = span['name']
        seconds = (int(span['endTimeUnixNano'])-int(span['startTimeUnixNano']))/1e9
        stages[name]['calls'] += 1
        stages[name]['seconds'] += seconds
    expected = {'face.prepare_retained_frames','daft.immich_face_pass',
                'immich.read_detection_markers','postgres.save_and_verify_face_results'}
    if not expected <= stages.keys():
        raise ValueError('missing_expected_batch_stage')
    print(json.dumps({'trace_id':trace_id,'span_count':len(spans),'timing':dict(stages)},indent=2))


if __name__ == '__main__':
    main()
