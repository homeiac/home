"""Read request-bound guest boot/journal evidence; never recover or signal work."""
import json
import argparse
from pathlib import Path
import sys
import uuid
from start_handoff import remote

GUEST=r'''import hashlib,json,pathlib,subprocess,sys
run=sys.argv[1];root=pathlib.Path('/var/tmp/evidence-job-'+run)
out={'boot_id':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'files':[],'json':{}}
for path in sorted(root.glob('*')):
 if not path.is_file():continue
 out['files'].append({'name':path.name,'size':path.stat().st_size})
 if path.suffix=='.json' and path.stat().st_size<=1048576:
  value=json.loads(path.read_bytes())
  out['json'][path.name]={'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
   'keys':list(value) if isinstance(value,dict) else [],
   'proof':{k:v for k,v in value.items() if k in ('pid','boot_id','request_sha256','state','exit_code','returncode','compute_reaped','group','pgid','all_reaped','child_waited','exit','reason','started','ended','schema')} if isinstance(value,dict) else {}}
raw=subprocess.check_output(['journalctl','--no-pager','-n','100','-o','json','-u','evidence-job-'+run],text=True,timeout=10)
out['journal']=[{'boot_id':v.get('_BOOT_ID'),'invocation':v.get('_SYSTEMD_INVOCATION_ID'),
 'message':v.get('MESSAGE'),'monotonic':v.get('__MONOTONIC_TIMESTAMP')}
 for line in raw.splitlines() if (v:=json.loads(line)) and any(x in v.get('MESSAGE','') for x in ('display_geometry.py','ValueError:','Main process exited','Failed with result','Started ','Stopped '))]
print(json.dumps(out))'''

READ=r'''import json,pathlib,sys
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes())
sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Target,Transport
from photo_geometry.local_transport import configure
configure(Transport,Target)
state=json.loads((pathlib.Path(cfg['root'])/'schedule/scheduler.json').read_bytes())
parent=next(v for v in state['parents'] if v.get('enrollment',{}).get('parent_claim',{}).get('asset')==p['asset'])
child=next(c for c in parent['children'] if c['backend']==p['backend'] and not c.get('accepted') and c['state']=='issued')
rt=json.loads(pathlib.Path(cfg['backends'][p['backend']]['runtime']['path']).read_bytes())
t=Transport(Target(rt['target']),pathlib.Path(cfg['inventory']),run_id=child['operation_id'])
code,raw=t.execute(['/usr/bin/python3','-c',p['guest'],child['operation_id']],timeout=20)
if code:raise ValueError('guest_evidence_read_failed')
print(json.dumps({'asset':p['asset'],'backend':p['backend'],'operation_id':child['operation_id'],
 'expected_request_sha256':child['request_sha256'],'unit':t.status(),'evidence':json.loads(raw)}))'''

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('asset',type=lambda value:str(uuid.UUID(value)))
    parser.add_argument('backend',nargs='?',default='pumped-piglet-vm105/cuda')
    parser.add_argument('--validate',action='store_true')
    args=parser.parse_args();asset=args.asset;backend=args.backend
    result=remote('pumped-piglet',READ,{'asset':asset,'backend':backend,'guest':GUEST})
    if args.validate:
        from geometry_upgrade import validate_archived_failure
        guard=result['evidence']['json']['guard.json']['proof']
        archive={'current_boot_id':uuid.UUID(result['evidence']['boot_id']).hex,
            'request_sha256':result['evidence']['json']['request.json']['sha256'],'guard':guard,
            'records':[{'boot':r['boot_id'],'invocation':r['invocation'],'message':r['message']}
                for r in result['evidence']['journal']]}
        validate_archived_failure(result['unit'],archive,result['expected_request_sha256'],guard)
        result['historical_failure_validated']=True
        result['native_cleanup_verified']=False
    Path('/private/tmp/video-reboot-proof-'+asset+'.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
