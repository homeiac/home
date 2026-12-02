"""Read compact remaining-work and backend holds from Piglet's native journals."""
import json
from pathlib import Path
from start_handoff import remote

CODE=r'''import collections,hashlib,json,pathlib,sqlite3,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());root=pathlib.Path(cfg['root'])
j=json.loads((root/'schedule/scheduler.json').read_bytes());out={'observed':time.time(),'disabled_backends':cfg.get('disabled_backends',[]),'parents':[]}
for p in j['parents']:
 if p['state'] in ('complete','no_claim'):continue
 rows={}
 for c in p['children']:
  row=rows.setdefault(c['backend'],{'accepted':0,'released':0,'held':[],'pending':0})
  if c.get('accepted'):row['accepted']+=1
  elif c['state']=='released':row['released']+=1
  elif c.get('error') or c.get('hold'):
   row['held'].append({'operation_id':c['operation_id'],'error':c.get('error'),'interval':c.get('request',{}).get('interval')})
  else:row['pending']+=1
 caches={b:{'ready':bool(c.get('ready')),'error':c.get('error'),'hold':c.get('hold')} for b,c in p.get('caches',{}).items()}
 out['parents'].append({'parent':p['enrollment_id'],'state':p['state'],'error':p.get('error'),'duration':p.get('enrollment',{}).get('plan',{}).get('duration'),'intervals':len(p.get('enrollment',{}).get('plan',{}).get('intervals',[])),'backends':rows,'caches':caches})
runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 out['jobs']=dict(db.execute('SELECT state,count(*) FROM jobs GROUP BY state'))
 out['outbox_columns']=[r[1] for r in db.execute('PRAGMA table_info(temporal_index_outbox)')]
 out['index_failure_examples']=db.execute("SELECT r.reason,count(*) FROM temporal_index_retries r JOIN temporal_index_outbox o ON o.event=r.event WHERE o.state='held' GROUP BY r.reason ORDER BY count(*) DESC LIMIT 3").fetchall()
 out['held_descriptors']=[{'descriptor':r[0],'exists':pathlib.Path(r[0]).is_file()} for r in db.execute("SELECT descriptor FROM temporal_index_outbox WHERE state='held' LIMIT 3")]
out['mac_files']=[p.name for p in (s/'mac-slave').iterdir() if p.is_file()]
for name,path in [('mac_progress',s/'mac-slave/progress.json'),('fleet_progress',s/'status.json')]:
 if path.exists():
  v=json.loads(path.read_bytes());out[name]={k:v[k] for k in ('observed','phase','offered_free','last_worker_contact') if k in v}
  out[name]['occupied_or_unknown']=v.get('scheduler',v.get('snapshot',{})).get('occupied_or_unknown')
print(json.dumps(out))
'''
if __name__=='__main__':
    result=remote('pumped-piglet',CODE,{})
    Path('/private/tmp/video-piglet-remaining.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
