"""Read-only source completion and declared pipeline metrics; no queue ownership."""
import argparse
import json
from pathlib import Path
import sys
import time

NODES=[('source','Source custody'),('frames','Retained frames'),('pose','Pose reuse / MPS gaps'),('tracking','Person tracking'),('clips','Baseline clips'),('views','Evidence views'),('enrich','Clip enrichment'),('clip_save','Clip validation / save'),('join','Per-video join'),('summary','Video enrichment'),('save','Video validation / save')]
EDGES=list(zip([n[0] for n in NODES],[n[0] for n in NODES][1:]))

def collect(root,store):
    config=json.loads((root/'config.json').read_bytes());profile=config['profile'];now=time.time();lines=[]
    def emit(name,value,**labels):
        fields={'profile':profile[:16],**labels}
        labels=','.join(f'{k}={json.dumps(str(v))}' for k,v in sorted(fields.items()))
        lines.append(f'household_rough_{name}{{{labels}}} {value}')
    database,_=store.native()
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        row=db.execute(f"SELECT count(*),count(*) FILTER(WHERE updated>%s) FROM {store.SCHEMA}.rough_campaign_sources WHERE profile=%s AND status='complete'",(now-900,profile)).fetchone()
    emit('source_results',row[0],backend='Mac + Piglet',engine='Daft / MPS / ChatGPT Luna')
    emit('source_results_per_minute',row[1]/15,backend='Mac + Piglet',engine='Daft / MPS / ChatGPT Luna',window_seconds=900)
    emit('detail_observed_timestamp_seconds',now)
    for i,(ident,title) in enumerate(NODES):
        row=i//2;column=(i%2) if row%2==0 else 1-i%2
        # Grafana anchors fixed coordinates at the panel center, not its top left.
        emit('pipeline_node',1,id=ident,title=title,subtitle='Declared stage',fixedX=column*200-100,fixedY=row*96-240,nodeRadius=18)
    for source,target in EDGES:emit('pipeline_edge',1,id=source+'-'+target,source=source,target=target,detail__basis='Declared dependency; inspect trace for execution')
    for path in (root/'worker_telemetry').glob('*.json'):
        d=json.loads(path.read_bytes())
        for key in ('pending','delivered','errors'):
            v=d.get(key)
            if isinstance(v,(int,float)):emit('telemetry_'+key,v,worker=path.stem)
        emit('telemetry_report_timestamp_seconds',path.stat().st_mtime,worker=path.stem)
    return '\n'.join(lines)+'\n'

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--server-code',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    sys.path.insert(0,str(a.server_code));import rollout_store
    data=collect(a.root,rollout_store);tmp=a.output.with_suffix('.partial');tmp.write_text(data);tmp.chmod(0o644);tmp.replace(a.output)
