"""Publish a finite explicit plan, replay exact ACKs, then query committed evidence.

This performs no inference, discovery dispatch, or production queue mutation.
"""
import argparse,json,subprocess,sys,time
from pathlib import Path
from rollout_io import pin,seal
from rollout_contract import encoded

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('plan',type=Path);a=p.parse_args();plan=json.loads(a.plan.read_bytes())
 out=a.plan.parent/'completion-attempts'/str(time.time_ns());seal(out/'plan.json',a.plan.read_bytes());rows=[]
 for index,item in enumerate(plan['items']):
  root=Path(item['root']);command=[sys.executable,str(Path(__file__).with_name('general_publish.py')),str(root),'--config',plan['config'],'--validator',plan['validator']]
  if item.get('rebind'):command+=['--rebind',item['rebind']]
  for review in item['reviews']:command+=['--review',review]
  row={'asset':item['asset'],'root':str(root),'input_sha256':pin(root/'input.json')}
  try:
   receipts=[]
   for label in ('publish','replay'):
    result=subprocess.run(command,capture_output=True,text=True,timeout=300)
    seal(out/f'{index}-{label}.stdout',result.stdout.encode());seal(out/f'{index}-{label}.stderr',result.stderr.encode())
    if result.returncode:raise RuntimeError(label+'_failed')
    receipts.append(json.loads(result.stdout))
   if receipts[0]!=receipts[1]:raise ValueError('exact_ack_replay_mismatch')
   query=subprocess.run([sys.executable,str(Path(__file__).with_name('query_general.py')),'--config',plan['config'],'--run',receipts[0]['run']],capture_output=True,text=True,timeout=60)
   seal(out/f'{index}-query.stdout',query.stdout.encode());seal(out/f'{index}-query.stderr',query.stderr.encode())
   if query.returncode:raise RuntimeError('fresh_query_failed')
   readback=json.loads(query.stdout);row.update(publication=receipts[0],query=readback,exact_ack_replay=True,status='verified')
  except (RuntimeError,ValueError,subprocess.TimeoutExpired) as exc:row.update(status='failed',error=str(exc))
  rows.append(row);seal(out/f'{index}-receipt.json',encoded(row));print(json.dumps({'asset':item['asset'],'status':row['status'],'run':row.get('publication',{}).get('run'),'error':row.get('error')}),flush=True)
 seal(out/'outcome.json',encoded({'plan_sha256':pin(a.plan),'items':rows,'observed':time.time(),'model_calls':0,'scale':False}))
 print(json.dumps({'outcome':str(out/'outcome.json'),'verified':sum(r['status']=='verified' for r in rows),'total':len(rows)}))
 if any(r['status']!='verified' for r in rows):sys.exit(1)
