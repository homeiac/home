"""Generate a Flux-managed Grafana view of observed Daft OTLP metrics."""
import json
from pathlib import Path
import yaml

ROOT=Path(__file__).resolve().parents[3]
DS={'type':'prometheus','uid':'prometheus'}
SELECTOR='service_name="household-video-daft",otel_scope_name="daft.execution.distributed"'

def panel(identifier:int,title:str,expr:str,x:int,y:int,w:int,h:int,unit:str='short',kind:str='stat',description:str='') -> dict:
    """Keep absent metrics visibly unknown and avoid mixing execution scopes."""
    return {'id':identifier,'title':title,'type':kind,'datasource':DS,
        'gridPos':{'x':x,'y':y,'w':w,'h':h},'description':description,
        'targets':[{'refId':'A','expr':expr,'instant':kind=='stat','range':kind!='stat',
                    'legendFormat':'{{otel_scope_query_id}} · {{node_type}} · {{node_id}}'}],
        'fieldConfig':{'defaults':{'unit':unit,'noValue':'No observation'},'overrides':[]},
        'options':{'reduceOptions':{'calcs':['lastNotNull'],'values':False},'legend':{'displayMode':'list','placement':'bottom'}}}

def main() -> None:
    """Publish evaluation telemetry without claiming canonical video acceptance."""
    selected=lambda name:f'{name}{{{SELECTOR}}}'
    panels=[{'id':1,'title':'Scope and interpretation','type':'text','gridPos':{'x':0,'y':0,'w':24,'h':4},
        'options':{'mode':'markdown','content':'Daft processing of retained household video frames. **Evaluation telemetry, not canonical video completion.** Rows and tasks are stage operations; they can include retries and repeated measurements. Existing body observations are reused. Canonical backlog, acceptance and indexing are on the [household video pipeline](/d/household-video-flow).\n\nThe driver and workers run on servers/Kubernetes. Missing metrics remain unknown. Historical counters cover the selected time range; GPU slots are logical admission slots, not reserved VRAM or compute fractions. Body/hand detections do not by themselves establish persistent joint tracks.'}}]
    cards=[
        ('Queries observed',f'count(count by (otel_scope_query_id) (max_over_time({selected("daft_rows_out_total")}[$__range])))','short','Distinct query IDs with output telemetry in the selected range; not videos.'),
        ('Active tasks now',f'sum({selected("daft_task_active")})','short','Instant distributed task gauge. Missing observations are not interpreted as zero.'),
        ('Recorded task completions',f'sum(max_over_time({selected("daft_task_completed_total")}[$__range]))','short','Per-stage counter maxima in range, including evaluation and retries; not unique accepted outputs.'),
        ('Recorded output rows',f'sum(max_over_time({selected("daft_rows_out_total")}[$__range]))','short','Rows emitted by all distributed stages; a row can pass through multiple stages.'),
        ('Latest telemetry scrape age',f'time() - max(max_over_time(timestamp({selected("daft_rows_out_total")})[$__range:30s]))','s','Age of the latest observed Prometheus sample. This is telemetry freshness, not a job heartbeat.'),
        ('Piglet GPU admission slots','max(kube_node_status_allocatable{node="k3s-vm-pumped-piglet-gpu",resource="nvidia_com_gpu"})','short','Advertised NVIDIA time-slicing slots; these do not partition VRAM or guarantee compute shares.'),
    ]
    for i,(title,expr,unit,description) in enumerate(cards):panels.append(panel(i+2,title,expr,4*i,4,4,4,unit,description=description))
    panels += [
        panel(8,'Output rows by query and stage',selected('daft_rows_out_total'),0,8,12,8,kind='timeseries',description='Distributed execution scope only. Stage counts are separate from unique frames and canonical publications.'),
        panel(9,'Execution time by query and stage',selected('daft_duration_microseconds_total')+' / 1000000',12,8,12,8,unit='s',kind='timeseries',description='Accumulated stage duration, not wall-clock duration or an end-to-end speedup claim.'),
    ]
    dashboard={'uid':'household-video-daft','title':'Daft · household video telemetry','schemaVersion':39,'version':1,'tags':['daft','otel','household-video'],'timezone':'browser','refresh':'30s','time':{'from':'now-6h','to':'now'},'panels':panels,
        'links':[{'title':'Canonical video pipeline','type':'link','url':'/d/household-video-flow'},{'title':'Workload overview','type':'link','url':'/d/knowledge-index'}]}
    dest=ROOT/'gitops/clusters/homelab/apps/photo-enrichment/daft-dashboard.yaml'
    resource={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'grafana-dashboard-household-video-daft','namespace':'monitoring','labels':{'grafana_dashboard':'1'},'annotations':{'grafana_folder':'Homelab'}},'data':{'household-video-daft.json':json.dumps(dashboard,indent=2)}}
    dest.write_text(yaml.safe_dump(resource,sort_keys=False))
    (Path(__file__).parent/'private/dashboard.json').write_text(json.dumps(dashboard,indent=2))
    print(dest)

if __name__=='__main__':main()
