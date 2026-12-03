"""Reveal exact read-only legacy probe failures without discarding guest stderr."""
import json
from pathlib import Path
from start_handoff import remote
from recover_legacy_claims import PROBE

READ=r'''import hashlib,json,pathlib,sys,time
p=json.load(sys.stdin);s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());sys.path.insert(0,cfg['dispatch_release']['path'])
from photo_geometry.remote_transport import Transport,Target
checked=json.loads((s/'relocation/legacy-claim-recovery/result-checked.json').read_bytes());rows=[]
for row in checked['results']:
 if row['state']!='held':continue
 base=pathlib.Path(row['base']);request=base/'package/job/request.json';raw=request.read_bytes();identity=json.loads((base/'fleet-control/identity.json').read_bytes())
 packet={'run_id':identity['run_id'],'request_sha256':hashlib.sha256(raw).hexdigest()}
 wrapper="import contextlib,io,json,sys,traceback; p=json.loads(sys.argv[1]);sys.argv=['legacy-probe',json.dumps(p['packet'])];out=io.StringIO();err=io.StringIO()\ntry:\n with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):exec(compile(p['probe'],'legacy-probe','exec'),{})\n result={'state':'verified','proof':json.loads(out.getvalue())}\nexcept Exception as error:result={'state':'held','type':type(error).__name__,'reason':str(error),'traceback':traceback.format_exc()}\nprint(json.dumps(result))"
 t=Transport(Target.STILL_FAWN,pathlib.Path(cfg['inventory']),run_id=identity['run_id'])
 try:
  _,output=t.execute(['/usr/bin/python3','-c',wrapper,json.dumps({'probe':p['probe'],'packet':packet})],timeout=25);detail=json.loads(output)
 except Exception as error:detail={'state':'transport_error','reason':type(error).__name__+':'+str(error)}
 local=[]
 for exit_path in (base/'fleet-control/children').glob('*/exit.json'):
  intent=exit_path.with_name('intent.json');raw=intent.read_bytes()
  local.append({'exit':json.loads(exit_path.read_bytes()),'intent':json.loads(raw),'intent_sha256':hashlib.sha256(raw).hexdigest()})
 rows.append({'asset':row['asset'],'base':str(base),'identity':identity,'invocations':local,**detail})
print(json.dumps({'observed':time.time(),'audit_observed':checked['observed'],'rows':rows,'claim_changes':0}))'''

if __name__=='__main__':
    result=remote('pumped-piglet',READ,{'probe':PROBE})
    Path('/private/tmp/video-legacy-hold-reasons.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
