"""One independently recoverable clip/video enrichment through existing Luna login."""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from PIL import Image,ImageDraw
from rollout_io import pin,seal
from rollout_contract import encoded,digest,schema,PROMPT,project
from rollout_telemetry import Telemetry

def infer(root:Path,worker:str):
    inp=json.loads((root/'input.json').read_bytes())
    telemetry=Telemetry(root/'telemetry',worker,'chatgpt/luna')
    with telemetry.span('pipeline.enrich',carrier=json.loads(os.environ.get('ROUGH_TRACE_CONTEXT','{}')) or inp.get('trace_context'),scope=inp['scope'],asset=inp['asset']) as parent:
        with telemetry.span('enrichment.prepare_views'):
            views=json.loads((root/'views.json').read_bytes());images=[]
            if len(views)!=len(inp['panels']):raise ValueError('canonical_view_inventory')
            for view,panel in zip(views,inp['panels']):
                path=root/view['image']
                if pin(path)!=view['sha256'] or view['source_sample_sha256']!=panel['sample']['sha256'] or view['frame_index']!=panel['frame_index']:raise ValueError('canonical_view_binding')
                images.append(path)
            seal(root/'schema.json',encoded(schema(inp['tracks'] or ['no_detected_person'])))
            context={k:v for k,v in inp.items() if k not in ('panels','trace_context')}
            context['observations_by_frame']=[{'frame_index':p['frame_index'],'time':p['sample']['time'],'tracks':[r['track'] for r in p['observations']]} for p in inp['panels']]
            prompt=PROMPT+'\nExact scope metadata: '+json.dumps(context,sort_keys=True)
            seal(root/'prompt.txt',prompt.encode())
        if not inp['tracks']:
            # No actor is invented; still retain a distinct no-detection outcome.
            answer={'actors':[],'scene':'unknown','coverage_caveat':'No native person detections in supplied witnesses; no role/face conclusions.','conflicts':[]}
            seal(root/'answer.json',encoded(answer));request={'model_requested':None,'input_sha256':digest(inp),'no_model_reason':'no_detected_tracks'}
            seal(root/'request.json',encoded(request));result={'exit':0,'request_sha256':pin(root/'request.json'),'answer_sha256':pin(root/'answer.json'),'usage':None,'trace_id':format(parent.get_span_context().trace_id,'032x')}
        else:
            cli=shutil.which('codex')
            if not cli:raise ValueError('existing_codex_missing')
            login=subprocess.run([cli,'login','status'],capture_output=True,text=True,timeout=15)
            if login.returncode or 'Logged in using ChatGPT' not in login.stdout+login.stderr:raise ValueError('existing_subscription_login_required')
            command=[cli,'exec','--ephemeral','--ignore-user-config','--skip-git-repo-check','--cd',str(root.resolve()),'--sandbox','read-only',
                '--disable','shell_tool','--disable','plugins','-c','web_search="disabled"','-c','forced_login_method="chatgpt"',
                '--json','--output-schema',str((root/'schema.json').resolve()),'--output-last-message',str((root/'answer.json').resolve()),
                '-m','gpt-6-luna','-c','model_reasoning_effort="high"']
            for path in images:command+=['--image',str(path.resolve())]
            command+=['-']
            request={'model_requested':'gpt-6-luna','reasoning_effort':'high','resolved_model_revision':None,'input_sha256':digest(inp),
                'producer_sha256':pin(Path(__file__)),'prompt_sha256':pin(root/'prompt.txt'),'schema_sha256':pin(root/'schema.json'),
                'views_sha256':pin(root/'views.json'),'command':command,'cli_sha256':pin(Path(cli)),
                'trace_id':format(parent.get_span_context().trace_id,'032x'),'observed':time.time(),'provider_queue_seconds':None,'provider_gpu_seconds':None}
            seal(root/'request.json',encoded(request));start=time.monotonic()
            with telemetry.span('enrichment.provider_request',model_requested='gpt-6-luna',reasoning_effort='high'):
                response=subprocess.run(command,input=prompt,capture_output=True,text=True,timeout=900)
            seal(root/'events.jsonl',response.stdout.encode());seal(root/'stderr.txt',response.stderr.encode())
            with telemetry.span('enrichment.parse'):
                events=[json.loads(s) for s in response.stdout.splitlines() if s.startswith('{')]
                result={'exit':response.returncode,'request_sha256':pin(root/'request.json'),
                    'answer_sha256':pin(root/'answer.json') if (root/'answer.json').exists() else None,
                    'events_sha256':pin(root/'events.jsonl'),'stderr_sha256':pin(root/'stderr.txt'),
                    'usage':next((e.get('usage') for e in reversed(events) if e.get('type')=='turn.completed'),None),
                    'client_elapsed_seconds':time.monotonic()-start,'trace_id':format(parent.get_span_context().trace_id,'032x')}
                if response.returncode:raise RuntimeError('provider_request_failed')
                answer=json.loads((root/'answer.json').read_bytes())
        with telemetry.span('enrichment.bind_claims'):
            projection=project(answer,inp);seal(root/'projection.json',encoded(projection))
        with telemetry.span('enrichment.persist'):
            seal(root/'result.json',encoded(result))
    telemetry.flush()
    return result

if __name__=='__main__':
    import sys
    try:infer(Path(sys.argv[1]),sys.argv[2])
    finally:Telemetry(Path(sys.argv[1])/'telemetry',sys.argv[2],'chatgpt/luna').flush()
