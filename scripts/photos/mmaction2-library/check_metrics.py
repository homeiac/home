"""Read actual served Prometheus metrics plus protected service observations."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);sys.path.insert(0,p['code']);from runtime_archive import K,ready_worker
code='import json,sys,urllib.request,urllib.parse; queries=json.load(sys.stdin); print(json.dumps({q:json.load(urllib.request.urlopen("http://kube-prometheus-stack-prometheus.monitoring.svc.cluster.local:9090/api/v1/query?"+urllib.parse.urlencode({"query":q}),timeout=15)) for q in queries}))'
queries=['{__name__=~"household_mmaction_.*"}','photo_frigate_service_up','photo_frigate_processing_milliseconds{kind="detector"}','photo_frigate_last_poll_timestamp_seconds','immich_queue_jobs{queue=~"face_detection|facial_recognition"}']
r=subprocess.run(K+['exec','-i',ready_worker()['metadata']['name'],'-c','ray-worker','--','python','-c',code],input=json.dumps(queries),capture_output=True,text=True,check=True,timeout=50)
print(json.dumps({'observed':time.time(),'queries':json.loads(r.stdout)}))'''

if __name__ == '__main__':
    code = json.loads(Path('/private/tmp/mmaction2-evidence/library-staged.json').read_bytes())['code']
    result = remote('pumped-piglet', READ, {'code': code})
    path = Path('/private/tmp/mmaction2-evidence/prometheus-'+str(__import__('time').time_ns())+'.json')
    path.write_text(json.dumps(result, indent=2))
    for query, response in result['queries'].items():
        print(json.dumps({'query': query, 'status': response['status'], 'series': len(response['data']['result']),
            'values': [{'metric': {k:v for k,v in r['metric'].items() if k in ('__name__','component','state','stage','worker','backend','asset','kind','queue')},
                        'value': r['value']} for r in response['data']['result']]}))
