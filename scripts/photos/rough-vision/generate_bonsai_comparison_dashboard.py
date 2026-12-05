"""Generate the manual saved-video comparison dashboard from reviewed Tempo evidence."""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote

import yaml

DATASOURCE = {'type':'tempo','uid':'photo-tempo'}
UID = 'video-bonsai-luna-review'
PROGRESS = '/d/household-video-daft/video-processing-c2b7-progress'


def text_panel(panel_id: int, title: str, markdown: str, y: int, height: int) -> dict:
    """Show reviewed observations with no asset identifiers or private media."""
    return {'id': panel_id, 'title': title, 'type': 'text',
            'gridPos': {'x': 0, 'y': y, 'w': 24, 'h': height},
            'options': {'mode': 'markdown', 'content': markdown}}


def waterfall(panel_id: int, backend: str, trace: dict, x: int, y: int) -> dict:
    """Present the exact retained Tempo trace with a full-screen Explore link."""
    trace_id = trace['trace_id']
    if not re.fullmatch('[0-9a-f]{32}',trace_id):
        raise ValueError('invalid_trace_id')
    query = {'refId':'A','queryType':'traceql','query':trace_id,'datasource':DATASOURCE}
    explore = {'datasource':'photo-tempo','queries':[query],'range':{'from':'now-24h','to':'now'}}
    return {'id': panel_id, 'title': f"{backend} · {trace['root_seconds']:.2f} s traced",
            'type':'traces','datasource': DATASOURCE,
            'targets':[query],'gridPos':{'x':x,'y':y,'w':12,'h':10},'options':{},
            'links':[{'title':'Open the full waterfall','url':'/explore?left='+quote(json.dumps(explore),safe=''),
                      'targetBlank':False}]}


def dashboard(cases: list[dict]) -> dict:
    """Show paired timings and visual checks for exactly three archived videos."""
    if [case['case'] for case in cases] != [1,2,3]:
        raise ValueError('three_reviewed_cases_required')
    summary = [
        '**Three previously indexed, non-cricket videos.** Both models saw the same saved middle frames. '
        'Bonsai also received the saved Luna text from the first and last clips. '
        'The Luna column is from the original run. No clips or annotations were written back.',
        '',
        '| Case | Luna request | RTX Bonsai request | Manual finding |',
        '| --- | ---: | ---: | --- |',
    ]
    for case in cases:
        luna,bonsai=(case['traces'][backend]['request_seconds'] for backend in ('Luna','Bonsai'))
        summary.append(f"| {case['name']} | {luna:.2f} s | {bonsai:.2f} s | Bonsai described the scene and added an unsupported change |")
    summary += [
        '',
        'Bonsai returned plain JSON in **1 of 3** cases. Two answers had Markdown fences. '
        'An earlier case 1 request at 192 tokens failed strict JSON parsing. '
        'The measured case 1 request reused cached prompt tokens; cases 2 and 3 did not.',
        '',
        'Request times are measured span durations. The Luna waterfalls include production publication. '
        'The Bonsai waterfalls measure this test and exclude index writes and the prior cost of the saved Luna descriptions.',
    ]
    panels=[text_panel(1,'Timing and quality', '\n'.join(summary),0,9)]
    for index,case in enumerate(cases):
        y=9+18*index
        start,end=case['middle_seconds']
        notes=(f"**Middle witness {start:.2f}–{end:.2f} seconds**\n\n"
               f"**Frame review.** {case['witness']}\n\n"
               f"**RTX Bonsai.** {case['bonsai']} Format: {case['format']}.\n\n"
               f"**Saved Luna.** {case['luna']}")
        panels += [text_panel(10+3*index,case['name'],notes,y,8),
                   waterfall(11+3*index,'Luna',case['traces']['Luna'],0,y+8),
                   waterfall(12+3*index,'RTX Bonsai',case['traces']['Bonsai'],12,y+8)]
    return {'id':None,'uid':UID,'title':'Video review · RTX Bonsai and Luna',
            'editable':False,'schemaVersion':39,'version':1,'timezone':'America/Los_Angeles',
            'tags':['video','manual-comparison'],'time':{'from':'now-24h','to':'now'},
            'links':[{'title':'Live video processing','type':'link','url':PROGRESS}],
            'panels':panels}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    view=dashboard(json.loads(args.review.read_bytes()))
    manifest={'apiVersion':'v1','kind':'ConfigMap',
              'metadata':{'name':'grafana-dashboard-video-bonsai-luna-review','namespace':'monitoring',
                          'labels':{'grafana_dashboard':'1'},'annotations':{'grafana_folder':'Homelab'}},
              'data':{UID+'.json':json.dumps(view,indent=2)}}
    args.output.write_text(yaml.safe_dump(manifest,sort_keys=False))


if __name__=='__main__':
    main()
