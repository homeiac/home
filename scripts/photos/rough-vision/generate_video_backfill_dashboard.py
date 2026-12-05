"""Generate the six-card Grafana backfill view with actual backend time series."""
import argparse
import json
from pathlib import Path
import yaml

UID='video-gps-face-backfill'
DS={'type':'prometheus','uid':'prometheus'}
BASE='job="proxmox-node-exporter",instance="pumped-piglet",profile=~"$profile"'


def metric(name: str, extra: str='') -> str:
    return 'video_backfill_'+name+'{'+BASE+(','+extra if extra else '')+'}'


def dashboard() -> dict:
    stamp='max('+metric('observed_timestamp_seconds')+')'
    gate=f' and on() (({stamp}) > time()-120 and ({stamp}) <= time()+5 and max({metric("up")}) == 1)'
    def value(name,extra=''):return 'sum('+metric(name,extra)+')'+gate
    panels=[{'id':1,'type':'row','title':'Executive summary · GPS description backfill',
             'collapsed':False,'gridPos':{'x':0,'y':0,'w':24,'h':1},'panels':[]}]
    def panel(title,expr,x,y,w=4,h=4,kind='stat',unit='short',legend='',description=''):
        p={'id':len(panels)+1,'title':title,'type':kind,'datasource':DS,'description':description,
           'gridPos':{'x':x,'y':y,'w':w,'h':h},
           'targets':[{'refId':'A','expr':expr,'instant':kind!='timeseries','range':kind=='timeseries','legendFormat':legend}],
           'fieldConfig':{'defaults':{'unit':unit,'decimals':2 if '/min' in unit else 0,
               'noValue':'Unknown','color':{'mode':'fixed','fixedColor':'blue'},
               'custom':{'drawStyle':'line','lineInterpolation':'linear','lineWidth':2,
                         'fillOpacity':8,'spanNulls':False,'showPoints':'never','axisCenteredZero':False}},'overrides':[]},
           'options':{'reduceOptions':{'calcs':['lastNotNull'],'values':False},'colorMode':'value','graphMode':'none'}}
        if kind=='timeseries':
            p['fieldConfig']['defaults']['color']={'mode':'palette-classic'}
            p['options']={'legend':{'displayMode':'table','placement':'bottom','calcs':['lastNotNull','max']},'tooltip':{'mode':'multi'}}
        panels.append(p)
    for i,(title,expr,description) in enumerate([
        ('Backfill ETA','max by(reason) ('+metric('eta_seconds')+')'+gate,
         'Combined Mac + Piglet ETA: pending and in-progress candidates divided by the trailing 15-minute resolution pace across the entire backfill. Each source-current whole-video refresh or confirmed GPS skip counts once, regardless of which hosts processed its chunks. Backend ETAs are never averaged. Held videos are excluded and remain in Needs review and Videos remaining. Assumes a similar future input mix; requires five resolutions and five minutes of history. Stale data or no recent progress withholds the estimate.'),
        ('Videos in scope',value('scope'),'Frozen authorized completed-video candidates. Incomplete and unprocessed library videos are excluded.'),
        ('Whole videos refreshed',value('videos','state="refreshed"'),'Source-current whole-video results committed to PostgreSQL, after their exact chunk descriptions. Replays do not add credit.'),
        ('Skipped · no location',value('videos','state="skipped"'),'Successful preflight found no useful saved location context. These are resolved candidates, not refreshed descriptions.'),
        ('Videos remaining',value('videos','state=~"pending|in_progress|needs_review"'),'All unresolved candidates, including review rows. Pending eligibility has not yet been determined.'),
        ('Needs review',value('videos','state="needs_review"'),'Read errors, held/failed/expired tasks, changed sources or unverified completion receipts.')]):
        panel(title,expr,i*4,1,unit='s' if i==0 else 'short',description=description)
        if i==0:
            panels[-1]['fieldConfig']['defaults'].update(noValue='Unavailable',displayName='${__field.labels.reason}')
            panels[-1]['options']['textMode']='value_and_name'
    for i,(title,name,unit) in enumerate([
        ('Results saved per minute by backend · videos','saved_per_minute','suffix: videos/min'),
        ('Results saved by backend','saved','suffix: videos')]):
        panel(title,'sum by(backend) ('+metric(name,'stage="general_video"')+')'+gate,
              i*12,5,12,8,'timeseries',unit,'{{backend}} · coordinator',
              'Actual execution host from committed task receipts; unknown remains unknown. Each source-current whole-video summary counts once. Rate is commits in the trailing 15 minutes divided by 15. Skips, chunks and face repairs are excluded. Provider inference runs remotely; this is not local GPU throughput.')
        if name=='saved':
            panels[-1]['targets'].append({'refId':'B','expr':value('videos','state="refreshed"'),
                'instant':False,'range':True,'legendFormat':'All backends · unique videos'})
            panels[-1]['fieldConfig']['overrides'].append({
                'matcher':{'id':'byName','options':'All backends · unique videos'},
                'properties':[{'id':'custom.lineWidth','value':3}]})
    panel('Chunk descriptions saved per minute by backend',
          'sum by(backend) ('+metric('saved_per_minute','stage="general_chunk"')+')'+gate,
          0,13,12,7,'timeseries','suffix: chunks/min','{{backend}} · coordinator',
          'Distinct source-current chunk publications, measured over 15 minutes. Chunk and video counts are never added.')
    panel('Active task claims by backend and stage',
          'sum by(backend,stage) ('+metric('active_claims')+')'+gate,
          12,13,12,7,'timeseries','short','{{backend}} · {{stage}}',
          'Unexpired durable task claims, not CPU/GPU occupancy or proof that a process is alive.')
    panels.append({'id':len(panels)+1,'type':'row','title':'Native face repair · separate scope',
        'collapsed':False,'gridPos':{'x':0,'y':20,'w':24,'h':1},'panels':[]})
    for i,(title,name,description) in enumerate([
        ('Face videos in scope','face_scope_videos','Videos with archived analysis keyframes in the authorized manifest.'),
        ('Keyframes in scope','face_scope_frames','Only the archived keyframe IDs selected in the manifest.'),
        ('Keyframes made eligible','face_repaired_frames','Last verified repair receipt has timeline visibility. This permits native grouping; it does not guarantee recognition.'),
        ('Recognition submitted','face_submitted_videos','Videos with native recognition job submission receipts; not a terminal recognition-job count.'),
        ('Identity links synced','face_synced_videos','Videos with a saved synchronization receipt for real Immich detection/person UUIDs. Unresolved identities remain null.'),
        ('Observation age','observed_timestamp_seconds','Freshness of this read-only observer; values older than two minutes are withheld.')]):
        expr='time()-'+stamp if name=='observed_timestamp_seconds' else value(name)
        panel(title,expr,i*4,21,unit='s' if name=='observed_timestamp_seconds' else 'short',description=description)
    panel('Backfill disposition over time','sum by(state) ('+metric('videos')+')'+gate,
          0,25,12,7,'timeseries','suffix: videos','{{state}}')
    panel('Time since durable progress','time()-max('+metric('last_progress_timestamp_seconds')+')'+gate,
          12,25,12,7,'timeseries','s','Progress age',
          'Includes saved summaries/chunks and successful skip receipts. An old value after all work is resolved does not mean failure.')
    panels.append({'id':len(panels)+1,'type':'text','title':'Scope, execution and completion',
        'gridPos':{'x':0,'y':32,'w':24,'h':5},'options':{'mode':'markdown','content':
        '**Distributed Daft backfill:** PostgreSQL GPS preflight queue → Still-Fawn evidence pages → independently claimed Mac/Piglet chunk descriptions → exact per-video join → whole-video summary. '
        '**Face repair:** verify retained keyframes → timeline eligibility → native Immich recognition → synchronize real identity links. '
        'Daft executes each stage and retries the same claim ID. PostgreSQL SKIP LOCKED claims, leases and atomic saves protect ownership across hosts. Saved provider replies are recovered without launching the model again; unknown outcomes are held. '
        'No media extraction is repeated. Old descriptions are preserved.\n\n'
        '**ETA uses recent candidate-resolution pace:** pending and in-progress candidates divided by unique verified refreshes plus confirmed skips per second over the last 15 minutes. '
        'Held videos stay visible in Needs review and Videos remaining, but do not hide the runnable-queue estimate. Their repair time is not estimated. '
        'It assumes a similar future mix of eligible videos and skips; larger or harder remaining videos can change the estimate. '
        'The top card remains visible with the reason when an estimate is unavailable. '
        'Skipped videos and refreshed videos remain separate. Backend lines identify actual coordinator hosts, not the external model provider’s GPU. '
        'Registered fleet backends and observed task hosts appear. Zero output is not proof of a healthy worker; active claims are leases, not process occupancy. '
        'Graphs accumulate from observer installation; prior publications are included in the starting total.\n\n'
        '[Pipeline and execution traces](/d/household-video-daft) · [Queue health and alerts](/d/video-enrichment-health)'}})
    return {'uid':UID,'title':'Video GPS and face backfill','schemaVersion':39,'version':4,
        'refresh':'30s','timezone':'browser','tags':['video','backfill','Daft'],
        'time':{'from':'now-3h','to':'now'},'panels':panels,
        'links':[{'title':'Video library overview','url':'/d/household-video-daft','type':'link'}],
        'templating':{'list':[{'name':'profile','label':'Backfill run','type':'query','datasource':DS,
            'refresh':1,'multi':False,'includeAll':False,
            'query':{'query':'label_values(video_backfill_scope, profile)','refId':'profiles'},'options':[]}]}}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--json',type=Path)
    args=parser.parse_args();value=dashboard()
    if args.json:args.json.write_text(json.dumps(value,indent=2))
    target=Path(__file__).resolve().parents[3]/'gitops/clusters/homelab/apps/photo-enrichment/video-backfill-dashboard.yaml'
    target.write_text(yaml.safe_dump({'apiVersion':'v1','kind':'ConfigMap',
        'metadata':{'name':'video-backfill-dashboard','namespace':'monitoring',
                    'labels':{'grafana_dashboard':'1'},'annotations':{'grafana_folder':'Homelab'}},
        'data':{UID+'.json':json.dumps(value,sort_keys=True)}},sort_keys=False,width=120))
    print(target)


if __name__=='__main__':main()
