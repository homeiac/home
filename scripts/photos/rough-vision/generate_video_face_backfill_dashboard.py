"""Provision a separate retained-frame face dashboard with the shared layout."""
import argparse
import json
from pathlib import Path

from urllib.parse import quote

import yaml

UID = 'video-face-backfill'
CURRENT_SOURCE = {'type':'prometheus','uid':'photo-library-eta-now'}
ROW = 'Executive summary · retained-frame face backfill'


def metric(name: str) -> str:
    """Select the face worker's single exported histogram-free series family."""
    return 'video_face_backfill_'+name+'{job="proxmox-node-exporter",instance="pumped-piglet"}'


def dashboard() -> dict:
    """Use the worker's observed completion and backlog for the face workload."""
    clock = 'max('+metric('observed_timestamp_seconds')+')'
    gate = f' and on() ({clock} > time()-180 and {clock} <= time()+5)'
    panels = [{'id':1, 'type':'row', 'title':ROW, 'collapsed':False,
               'gridPos':{'x':0,'y':0,'w':24,'h':1}, 'panels':[]}]
    cards = [
        ('Face backfill ETA','eta_seconds','s','Runnable retained frames divided by recent pace. Fresh detections qualify the stronger estimate. The provisional estimate uses all saved results, including recovery of existing detections. Held frames are excluded.'),
        ('Videos in inventory','inventory_videos','short','All registered videos. Videos without retained frames are awaiting upstream input.'),
        ('Videos with retained frames','videos_with_frames','short','Source-current videos eligible for the retained-frame backfill. GPS is independent.'),
        ('Frames verified','completed_frames','short','Source-bound frames with native detection and recognition evidence. Includes reused results and verified zero-face frames.'),
        ('Frames remaining','remaining_frames','short','Retained frames awaiting verified native completion, including held frames.'),
        ('Frames held','held_frames','short','Remaining frames in videos held for a retry or blocked by source or native queue errors.'),
    ]
    charts = [
        ('Results saved per minute by backend · frames','frames_per_minute','suffix: frames/min','Unique source-bound native completions per minute in the recent window.'),
        ('Results saved by backend','saved_frames','suffix: frames','Source-current frames durably completed since this face backfill started.'),
    ]
    for index, (title, name, unit, description) in enumerate(cards+charts):
        chart = index >= len(cards)
        position = {'x':(index-len(cards))*12,'y':5,'w':12,'h':8} if chart else {'x':index*4,'y':1,'w':4,'h':4}
        panels.append({
            'id':index+2, 'type':'timeseries' if chart else 'stat', 'title':title,
            'datasource':{'type':'prometheus','uid':'prometheus'}, 'gridPos':position,
            'description':description,
            'targets':[{'refId':'A','expr':('max by(backend) ' if chart else 'max')+'('+metric(name)+')'+gate,
                        'instant':not chart,'range':chart,'legendFormat':'{{backend}}'}],
            'fieldConfig':{'defaults':{'unit':unit,'noValue':'No recent save rate' if index==0 else 'Unknown',
                'color':{'mode':'palette-classic'} if chart else {'mode':'fixed','fixedColor':'blue'},
                'custom':{'drawStyle':'line','lineWidth':2,'spanNulls':False}},'overrides':[]},
            'options':{'legend':{'displayMode':'table','placement':'bottom'},'tooltip':{'mode':'multi'}} if chart
                else {'reduceOptions':{'calcs':['lastNotNull']},'colorMode':'value','graphMode':'none'},
        })
    fresh = 'max('+metric('eta_seconds')+')'
    remaining = 'clamp_min(max('+metric('remaining_frames')+') - max('+metric('held_frames')+'), 0)'
    pace = 'max('+metric('frames_per_minute')+')'
    provisional = f'({remaining} * 60 / ({pace} > 0))'
    panels[1]['targets'][0]['expr'] = (
        f'(label_replace({fresh}, "estimate", "Fresh detection pace", "", "") or on() '
        f'label_replace({provisional} and on() ({remaining} > 0), "estimate", "Provisional: current save pace", "", ""))'+gate)
    panels[1]['targets'][0]['expr'] = (
        f'({panels[1]["targets"][0]["expr"]})'
        f' or on() (vector(-3) and on() ({remaining} == 0) and on() (max({metric("remaining_frames")}) > 0){gate})'
        f' or on() (vector(-2){gate}) or on() vector(-1)')
    panels[1]['fieldConfig']['defaults']['mappings'] = [{'type':'value','options':{
        '-1':{'text':'Report delayed','index':0},
        '-2':{'text':'No recent save rate','index':1},
        '-3':{'text':'All remaining frames held','index':2},
    }}]
    panels[1]['fieldConfig']['defaults']['displayName'] = '${__field.labels.estimate}'
    panels[1]['options']['textMode'] = 'value_and_name'
    for panel in panels[1:7]:
        panel['datasource'] = CURRENT_SOURCE.copy()
        panel['targets'][0]['datasource'] = CURRENT_SOURCE.copy()
        if panel['id'] != 2:
            panel['targets'][0]['expr'] = panel['targets'][0]['expr'].removesuffix(gate)
            panel['description'] += ' Shows the last verified observer report at the current time.'
        else:
            panel['description'] += ' Uses the current observer and recent pace regardless of the dashboard time range.'
    for position, metric_name in ((7,'saved_per_minute_by_bridge'),(8,'saved_by_bridge')):
        panels[position]['targets'].append({'refId':'B','expr':'max by(backend) ('+metric(metric_name)+')'+gate,
                                          'instant':False,'range':True,'legendFormat':'{{backend}}'})
        panels[position]['targets'][0]['legendFormat'] = 'All bridges · unique frames'
    panels.append({'id':10,'type':'text','title':'Scope and completion',
        'gridPos':{'x':0,'y':17,'w':24,'h':5},'options':{'mode':'markdown','content':
        'The live scope grows as the video index retains new frames. Piglet runs Daft and dispatches bounded batches through the configured clients. Backend lines show clients that published verified frames. The clients hand off to the '
        'native Immich queues. PostgreSQL records frame and face IDs bound to the exact source and sample. '
        'Immich can complete recognition and leave a detected face without a person match. A zero-face frame '
        'requires a native detection completion marker.\n\n'
        '[GPS description backfill](/d/video-gps-face-backfill) · [Video library overview](/d/household-video-daft)'}})
    for index, (title, name, description) in enumerate([
        ('Configured Daft batch slots','client_slots','Current per-source concurrency limit on the Daft dispatcher.'),
        ('Active Daft batches','active_batches','Distinct source batches in flight at the last observer update.'),
        ('Fresh detections saved · 15 min','fresh_detections_recent','Verified newly uploaded frames saved in the trailing window. This is the count used for the fresh-detection ETA.'),
    ]):
        panels.append({'id':11+index,'title':title,'type':'stat','description':description,
                       'datasource':{'type':'prometheus','uid':'prometheus'},
                       'gridPos':{'x':index*6,'y':13,'w':6,'h':4},
                       'targets':[{'refId':'A','expr':'max('+metric(name)+')'+gate,'instant':True,'range':False}],
                       'options':{'reduceOptions':{'calcs':['lastNotNull']},'graphMode':'none'},
                       'fieldConfig':{'defaults':{'unit':'short','noValue':'Unknown'},'overrides':[]}})
    panels.append({'id':14,'title':'Age of verified report','type':'stat',
                   'description':'Elapsed time since the last complete observer report. Above three minutes, the ETA reports a delay.',
                   'datasource':CURRENT_SOURCE.copy(),'gridPos':{'x':18,'y':13,'w':6,'h':4},
                   'targets':[{'refId':'A','expr':f'clamp_min(time() - {clock}, 0)',
                               'datasource':CURRENT_SOURCE.copy(),'instant':True,'range':False}],
                   'options':{'reduceOptions':{'calcs':['lastNotNull']},'graphMode':'none'},
                   'fieldConfig':{'defaults':{'unit':'s','noValue':'No verified report'},'overrides':[]}})
    explore = {'datasource':'photo-tempo','queries':[{'refId':'A','queryType':'traceql',
               'query':'{ resource.service.name = "household-video-face-backfill" }'}],
               'range':{'from':'now-3h','to':'now'}}
    return {'uid':UID,'links':[{'title':'Face batch traces','type':'link',
                                'url':'/explore?left='+quote(json.dumps(explore))}],'title':'Video face backfill','schemaVersion':39,'refresh':'30s','timezone':'browser',
            'tags':['video','face','Daft','backfill'],'time':{'from':'now-3h','to':'now'},'panels':panels}


def main() -> None:
    """Write the Grafana sidecar ConfigMap."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--queries-output', type=Path)
    args = parser.parse_args()
    config = {'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'video-face-backfill-dashboard',
        'namespace':'monitoring','labels':{'grafana_dashboard':'1'},'annotations':{'grafana_folder':'Homelab'}},
        'data':{UID+'.json':json.dumps(dashboard(),sort_keys=True)}}
    args.output.write_text(yaml.safe_dump(config,sort_keys=False))
    if args.queries_output:
        queries = [target['expr'] for panel in dashboard()['panels'] if panel.get('datasource') == CURRENT_SOURCE
                   for target in panel['targets']]
        args.queries_output.write_text('\n'.join(queries)+'\n')


if __name__ == '__main__':
    main()
