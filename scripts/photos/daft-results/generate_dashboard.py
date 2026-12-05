"""Generate a simple video progress view with Daft OTel execution."""
import json
from pathlib import Path
import sys
import yaml

ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'scripts/knowledge-index'))
from enrichment_overview import native_video_query, native_video_states, native_video_metric

DS={'type':'prometheus','uid':'prometheus'}


def panel(identifier,title,targets,x,y,w=12,h=8,kind='timeseries',unit='short',description=''):
    result={'id':identifier,'title':title,'type':kind,'datasource':DS,
        'gridPos':{'x':x,'y':y,'w':w,'h':h},'description':description,
        'targets':[{'refId':chr(65+i),'expr':expression,'legendFormat':legend,
                    'instant':kind in ('stat','bargauge'),'range':kind=='timeseries'}
                   for i,(expression,legend) in enumerate(targets)],
        'fieldConfig':{'defaults':{'unit':unit,'decimals':0,'noValue':'Unavailable',
            'custom':{'drawStyle':'line','lineWidth':2,'fillOpacity':5,'spanNulls':False}},'overrides':[]},
        'options':{'reduceOptions':{'calcs':['lastNotNull'],'values':False},
            'orientation':'horizontal','displayMode':'basic',
            'legend':{'displayMode':'table','placement':'bottom','calcs':['lastNotNull']},
            'tooltip':{'mode':'multi'}}}
    if kind in ('bargauge','stat'):
        # Counts compare completed work; Grafana's default red-at-80 threshold
        # implies failure precisely when a backend has completed more work.
        result['fieldConfig']['defaults']['color']={'mode':'fixed','fixedColor':'blue'}
    return result


def main():
    total=native_video_states('.*')
    done=native_video_states('complete|reused')
    remaining=f'({total}) - ({done})'
    blocked=native_video_states('failed|withheld_metadata|blocked_source')
    pending=native_video_query('index_entries','state="pending"')
    age='time() - max('+native_video_metric('observed_timestamp_seconds')+')'
    panels=[{'id':1,'type':'text','title':'Video progress',
        'gridPos':{'x':0,'y':0,'w':24,'h':2},'options':{'mode':'markdown','content':
        '**Videos:** accepted completion, including reused results. Left includes blocked/withheld videos. '
        '**Index entries:** accepted results awaiting searchable publication. '
        '**Daft activity:** OTel tasks, separate from completed videos. Stale data displays Unavailable.'}}]
    cards=[('Total videos',total,'short'),('Complete',done,'short'),('Left',remaining,'short'),
           ('Need attention',blocked,'short'),('Waiting for indexing',pending,'short'),('Data age',age,'s')]
    for i,(title,expr,unit) in enumerate(cards):
        panels.append(panel(i+2,title,[(expr,title)],i*4,2,4,4,'stat',unit))
    panels.append(panel(8,'Video progress',[(done,'Complete'),(remaining,'Left'),(blocked,'Need attention')],0,6,
        description='Unique canonical source videos. Reused results count toward completion; retries and Daft intermediate rows do not.'))
    panels.append(panel(9,'Index progress',[(native_video_query('index_entries','state="indexed"'),'Indexed from queue'),
        (pending,'Waiting'),(native_video_query('index_entries','state="held"'),'Held')],12,6,
        description='Native accepted-result outbox. Indexed-from-queue excludes the pre-existing index baseline.'))
    panels.append(panel(10,'Native completed videos by backend',[(native_video_query('accepted_outputs',by='backend'),'{{backend}}')],0,14,
        kind='bargauge',description='Existing native pipeline completions, including historical work; these are not Daft video completions. Colors do not indicate errors. Unknown attribution stays explicit. Reused outputs are included in Complete, not credited as fresh backend work.'))
    selector='service_name="household-video-daft",otel_scope_name="daft.execution.distributed"'
    tasks='sum by (workload_backend,node_id) (daft_task_completed_total{'+selector+'})'
    panels.append(panel(11,'Daft OTel · reported tasks',[(tasks,'{{workload_backend}} · plan {{node_id}}')],12,14,
        description='Per-query completed-task counters currently retained by the collector, grouped by reporter backend and plan node. New queries start new series, so a rate would miss initial completions. Series can expire; this is activity evidence, not unique videos or physical executor identity.'))
    fresh='((max(household_video_daft_observed_timestamp_seconds) > time() - 300) and (max(household_video_daft_observed_timestamp_seconds) <= time() + 5))'
    for identifier,title,metric,x in ((12,'Daft videos with frames','verified_assets',0),
        (13,'Daft retained frames','verified_frames',4),(14,'Daft codec keyframes','codec_keyframes',8)):
        expression='sum(household_video_daft_'+metric+') and on() '+fresh
        panels.append(panel(identifier,title,[(expression,title)],x,22,4,4,'stat',
            description='Committed supplemental PostgreSQL evidence with durable frame custody. Separate from native inference completion; source versions and retries are explicit.'))
    frames='sum by (backend,executor) (household_video_daft_verified_frames) and on() '+fresh
    panels.append(panel(15,'Daft retained frames by producer',[(frames,'{{backend}} · {{executor}}')],12,22,
        kind='bargauge',description='Real PostgreSQL frame rows attributed to the GPU producer recorded in their validated receipts. Includes retained frame versions, not native completed videos.'))
    coverage_fresh='((max(household_video_evidence_observed_timestamp_seconds) > time() - 900) and (max(household_video_evidence_observed_timestamp_seconds) <= time() + 5))'
    def coverage(expression):
        return '('+expression+') and on() '+coverage_fresh
    panels.append({'id':16,'type':'text','title':'Completed-video evidence coverage',
        'gridPos':{'x':0,'y':30,'w':24,'h':3},'options':{'mode':'markdown','content':
        'Only **completed/reused videos** are included below. **Frames** are retained interval samples, '
        'not proof of codec keyframes. **Joint receipts** can contain no supported poses. '
        '**Action receipts** contain anonymous wrist-motion candidates, not confirmed semantic actions or face identity. '
        'Recorded = valid receipt and present referenced frames; JPEG bytes are not freshly rehashed. '
        '**recorded_on_mac** is a retained snapshot of actual Mac custody, not a claim that Piglet has those files. '
        'Frame basis distinguishes extraction-stage frames from retained joint samples. '
        'Missing/invalid/ambiguous evidence remains visible in the searchable table. '
        'Durable per-source details and receipt hashes: PostgreSQL `household_video_coverage.current_videos`; '
        'Piglet `coordinator-v1/evidence-coverage/`. Stage digests and frame presence '
        'are rechecked every refresh; each generation retains its original check time and '
        'a separate observation receipt binds the latest successful recheck.'}})
    coverage_cards=[('Completed cohort','max(household_video_evidence_completed)'),
        ('With retained frames','sum(max by(state)(household_video_evidence_coverage{stage="frames",state=~"recorded|recorded_on_mac"}))'),
        ('With joint receipts','sum(max by(state)(household_video_evidence_coverage{stage="joints",state=~"recorded|recorded_on_mac"}))'),
        ('With action receipts','sum(max by(state)(household_video_evidence_coverage{stage="actions",state=~"recorded|recorded_on_mac"}))'),
        ('With supported poses','max(household_video_evidence_positive{stage="joints"})'),
        ('With action candidates','max(household_video_evidence_positive{stage="actions"})')]
    for i,(title,expression) in enumerate(coverage_cards):
        panels.append(panel(17+i,title,[(coverage(expression),title)],4*i,33,4,4,'stat'))
    panels.append(panel(23,'Recorded evidence coverage',[(coverage('sum by(stage)(max by(stage,state)(household_video_evidence_coverage{state=~"recorded|recorded_on_mac"}))'),'{{stage}}')],0,37,
        description='Number of completed source versions with recorded stage evidence. Missing receipts are never assumed empty.'))
    panels.append(panel(24,'Evidence gaps by stage',[(coverage('max by(stage,state)(household_video_evidence_coverage{state!~"recorded|recorded_on_mac"})'),'{{stage}} · {{state}}')],12,37,
        description='Completed/reused cohort only; no unfinished-video recovery counts.'))
    table=panel(25,'Which completed videos have frames, joints and action candidates?',
        [(coverage('max by(asset,video,frames,joints,actions,frame_basis,custody)(household_video_evidence_asset_info)'),'')],0,45,24,15,'table',
        description='One row per completed asset, with exact stage status. Filter column values to find gaps; use asset UUID to join the durable PG record. recorded does not mean positive detections or recognized semantic actions.')
    table['targets'][0].update(instant=True,range=False,format='table')
    table['transformations']=[{'id':'organize','options':{'excludeByName':{'Time':True,'Value':True},
        'indexByName':{'video':0,'asset':1,'frames':2,'joints':3,'actions':4,'frame_basis':5,'custody':6},
        'renameByName':{'video':'Video','asset':'Asset','frames':'Frames','joints':'Joint receipt','actions':'Action candidate receipt'}}}]
    table['options']={'showHeader':True,'cellHeight':'sm','enablePagination':True,
        'footer':{'show':True,'reducer':['count'],'countRows':True,'fields':''}}
    table['fieldConfig']['defaults']['custom']={'filterable':True,'align':'auto'}
    panels.append(table)
    panels.append(panel(26,'Oldest Mac custody snapshot age',[(coverage('time() - min(household_video_evidence_mac_checked_timestamp_seconds)'),'Mac snapshot age')],0,60,8,4,'stat','s',
        description='Actual oldest external file-presence check used in this coverage generation. Piglet refreshes do not make a Mac snapshot newer. Mac-only evidence stays location-qualified.'))
    sys.path.insert(0,str(ROOT/'scripts/photos/mmaction2-library'))
    from dashboard import panels as action_panels
    for existing in panels:
        existing['gridPos']['y'] += 36
    panels = action_panels(panel) + panels
    dashboard={'uid':'household-video-daft','title':'Video processing · progress','schemaVersion':39,'version':12,
        'tags':['daft','otel','household-video'],'timezone':'America/Los_Angeles','refresh':'30s',
        'time':{'from':'now-24h','to':'now'},'panels':panels,
        'links':[{'title':'Pipeline details','type':'link','url':'/d/household-video-flow'},
                 {'title':'Look up a trace in Explore','type':'link','url':'/explore'},
                 {'title':'Workload overview','type':'link','url':'/d/knowledge-index'}]}
    sys.path.insert(0,str(ROOT/'scripts/photos/rough-vision'))
    from rough_dashboard import add as add_rough
    add_rough(dashboard,detail=True,trace_details=False)
    from general_stage_dashboard import add as add_general
    add_general(dashboard,detail=True,trace_details=False)
    from library_pipeline import add as add_library
    add_library(dashboard,panel)
    resource={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'grafana-dashboard-household-video-daft',
        'namespace':'monitoring','labels':{'grafana_dashboard':'1'},'annotations':{'grafana_folder':'Homelab'}},
        'data':{'household-video-daft.json':json.dumps(dashboard,indent=2)}}
    dest=ROOT/'gitops/clusters/homelab/apps/photo-enrichment/daft-dashboard.yaml'
    dest.write_text(yaml.safe_dump(resource,sort_keys=False))
    (Path(__file__).parent/'private').mkdir(exist_ok=True)
    (Path(__file__).parent/'private/dashboard.json').write_text(json.dumps(dashboard,indent=2))
    print(dest)


if __name__=='__main__':main()
