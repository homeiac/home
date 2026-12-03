"""Read compact server scheduler state and actual controller wait/child processes."""
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'server-migration'))
from start_handoff import remote

READ=r'''import collections,json,pathlib,subprocess,time
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mac-slave')
raw=subprocess.check_output(['systemctl','show','household-video-mac-dispatch','-p','MainPID','-p','ActiveState','-p','SubState','-p','NRestarts'],text=True)
unit=dict(v.split('=',1) for v in raw.splitlines());out={'observed':time.time(),'unit':unit,'drain':(root/'DRAIN').exists()}
state=json.loads((root/'schedule/scheduler.json').read_bytes());out['parent_states']=dict(collections.Counter(p['state'] for p in state['parents']))
cfg=json.loads((root/'config.json').read_bytes());runtime=json.loads(pathlib.Path(cfg['backends'][cfg['backend']]['runtime']['path']).read_bytes())
geometry=runtime['execution_profile']['code_sha256']['cricket.display_geometry']
out['qualified_completed']=[p['enrollment']['parent_claim']['asset'] for p in state['parents'] if p['state']=='complete' and
 any(c.get('accepted') and c.get('request',{}).get('execution_profile',{}).get('code_sha256',{}).get('cricket.display_geometry')==geometry for c in p['children'])]
out['active']=[{'asset':p.get('enrollment',{}).get('parent_claim',{}).get('asset'),'state':p['state'],
 'hold':p.get('hold'),'error':p.get('error'),'renewal':p.get('renewal'),'recovery':p.get('recovery'),
 'children':len(p['children']),'child_states':dict(collections.Counter(c['state'] for c in p['children'])),
 'latest':[{'id':c['operation_id'],'state':c['state'],'error':c.get('error'),'hold':c.get('hold'),
 'geometry':c.get('request',{}).get('execution_profile',{}).get('code_sha256',{}).get('cricket.display_geometry')}
 for c in p['children'][-2:]]} for p in state['parents'] if p['state'] not in ('no_claim','complete')]
for name in ('progress','worker','error'):
 path=root/(name+'.json')
 if path.exists():
  v=json.loads(path.read_bytes());out[name]={k:v[k] for k in ('observed','received','running','offered_free','error') if k in v}
pid=int(unit['MainPID']);out['processes']=[]
def process(pid,depth=0):
 path=pathlib.Path('/proc',str(pid))
 try:
  status=dict(line.split(':',1) for line in (path/'status').read_text().splitlines() if ':' in line)
  argv=(path/'cmdline').read_bytes().split(b'\0')
  out['processes'].append({'pid':pid,'name':status['Name'].strip(),'state':status['State'].strip(),
   'rss':status.get('VmRSS','').strip(),'wait':(path/'wchan').read_text(),'argv0':pathlib.Path(argv[0].decode()).name,
   'schedule_fds':[str(p.resolve()) for p in (path/'fd').iterdir() if '/schedule/' in str(p.resolve())]})
  if depth<3:
   for child in (path/'task'/str(pid)/'children').read_text().split():process(int(child),depth+1)
 except (OSError,ProcessLookupError):pass
if pid:process(pid)
out['journal']=subprocess.check_output(['journalctl','--no-pager','-u','household-video-mac-dispatch','-n','12','-o','cat'],text=True)
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('pumped-piglet',READ,{})
    Path('/private/tmp/video-mac-dispatch-process.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
