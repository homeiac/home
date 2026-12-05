"""Generate the manual saved-video comparison dashboard from reviewed Tempo evidence."""
import argparse
from html import escape
import json
import re
from pathlib import Path
from statistics import median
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


def waterfall(panel_id: int, backend: str, trace: dict, x: int, y: int, width: int = 12) -> dict:
    """Present the exact retained Tempo trace with a full-screen Explore link."""
    trace_id = trace['trace_id']
    if not re.fullmatch('[0-9a-f]{32}',trace_id):
        raise ValueError('invalid_trace_id')
    query = {'refId':'A','queryType':'traceql','query':trace_id,'datasource':DATASOURCE}
    explore = {'datasource':'photo-tempo','queries':[query],'range':{'from':'now-24h','to':'now'}}
    return {'id': panel_id, 'title': f"{backend} · {trace['root_seconds']:.2f} s traced",
            'type':'traces','datasource': DATASOURCE,
            'targets':[query],'gridPos':{'x':x,'y':y,'w':width,'h':10},'options':{},
            'links':[{'title':'Open the full waterfall','url':'/explore?left='+quote(json.dumps(explore),safe=''),
                      'targetBlank':False}]}


def markdown_text(value: str) -> str:
    """Escape returned text for a Grafana Markdown panel."""
    special = (chr(92), chr(96), '*', '_', '[', ']', '|')
    return escape(value).translate(str.maketrans({char: chr(92) + char for char in special}))


def output_notes(backend: str, result: dict) -> str:
    """Display the returned strings as text without treating them as Markdown."""
    lines = [f"**{backend} · {result['format']}**"]
    if result['answer'] is None:
        lines.append('No readable answer with the requested fields.')
    else:
        for field in ('current', 'change', 'uncertainty'):
            value = markdown_text(result['answer'][field])
            lines.append(f"- **{field.title()}** {value}")
    return '\n'.join(lines)


def timed_answer(label: str, answer: dict) -> str:
    """Show the returned description and changes at their exact witness times."""
    changes = [
        f"- **{item['start']:.2f}–{item['end']:.2f} s** {markdown_text(item['change'])}"
        for item in answer['comparisons']
    ]
    note = f"**{label}** {markdown_text(answer['description'])}\n\n" + '\n'.join(changes)
    uncertainty = answer.get('uncertainty')
    return note + (f"\n\n**Uncertainty** {markdown_text(uncertainty)}" if uncertainty else '')


def dashboard(cases: list[dict], live_traces: list[dict]) -> dict:
    """Show manually reviewed, matched-input results and earlier trace context."""
    if [case['case'] for case in cases] != [1,2,3]:
        raise ValueError('three_reviewed_cases_required')
    summary = [
        '**Three non-cricket videos.** The matched Luna and RTX runs used the same '
        'instruction, JSON schema, saved Luna endpoint descriptions, and ordered first, middle and last image groups. '
        'The instruction asks for “no clear change” when the images do not establish one.',
        '',
        '| Case | Piglet RTX Bonsai | Mac Metal Bonsai | Tuned Luna | Frame review |',
        '| --- | ---: | ---: | ---: | --- |',
    ]
    for case in cases:
        summary.append(f"| {case['name']} | {case['direct_trace']['request_seconds']:.2f} s | "
                       f"{case['mac_trace']['request_seconds']:.2f} s | "
                       f"{case['tuned_trace']['request_seconds']:.2f} s | {case['direct_finding']} |")
    summary += [
        '',
        f"On the original matched prompts, median request time went from "
        f"{median(case['matched_traces']['Luna']['request_seconds'] for case in cases):.2f} s for Luna to "
        f"{median(case['matched_traces']['Bonsai']['request_seconds'] for case in cases):.2f} s for Piglet RTX Bonsai.",
        '',
        'Earlier runs are shown separately. The original Luna and Bonsai runs saw the middle images only. '
        'The first Bonsai endpoint run supplied three image groups and used interleaved labels. '
        'The matched rerun gives both models one text block with the ordered image list.',
        '',
        'The tuned runs receive one full image per sampled frame and compare adjacent pairs. '
        'The final RTX prompt uses simple named pairs. An earlier RTX prompt with an example abstention '
        'returned “no clear change” on all seven pairs. The mirror view has four frames in one request. '
        'Times are client request durations. The tuned and matched trials did not save to the index. '
        'The original Luna waterfalls include the production save.',
        '',
        'The Mac and Piglet Bonsai requests used matching weight and vision-projector checksums. '
        'Only the serving alias differs in the requests. Mac offered two concurrent requests and Piglet used one. '
        'The first five waterfalls below are live examples, with their clip or whole-video scope in the title.',
    ]
    if len(live_traces) != 5:
        raise ValueError('five_live_trace_examples_required')
    panels=[text_panel(1,'Luna to Bonsai · Piglet and Mac', '\n'.join(summary),0,16)]
    for index,trace in enumerate(live_traces):
        x, y, width = (8*index,16,8) if index < 3 else (12*(index-3),26,12)
        panels.append(waterfall(90+index,trace['label'],trace,x,y,width))
    for index,case in enumerate(cases):
        y=36+62*index
        start,end=case['middle_seconds']
        notes=(timed_answer('Piglet RTX Bonsai',case['direct_answer'])+'\n\n'
               + timed_answer('Mac Metal Bonsai',case['mac_answer'])+'\n\n'
               + timed_answer('Tuned Luna',case['tuned_answer'])+'\n\n'
               + f"**Earlier middle witness {start:.2f}–{end:.2f} seconds**\n\n"
               f"**Frame review.** {case['witness']}\n\n"
               + output_notes('RTX Bonsai (matched)',case['matched_answers']['Bonsai'])+'\n\n'
               + output_notes('Luna (matched)',case['matched_answers']['Luna'])+'\n\n'
               + f"**Earlier RTX Bonsai with endpoint images.** {markdown_text(case['visual_anchor_change'])}\n")
        panels += [text_panel(10+3*index,case['name'],notes,y,32),
                   waterfall(60+index,'Piglet RTX Bonsai · tuned',case['direct_trace'],0,y+32),
                   waterfall(80+index,'Mac Metal Bonsai · same inputs',case['mac_trace'],12,y+32),
                   waterfall(50+index,'Luna · tuned',case['tuned_trace'],0,y+42,8),
                   waterfall(40+2*index,'RTX Bonsai · matched',case['matched_traces']['Bonsai'],8,y+42,8),
                   waterfall(41+2*index,'Luna · matched',case['matched_traces']['Luna'],16,y+42,8),
                   waterfall(11+3*index,'Luna · earlier middle only',case['traces']['Luna'],0,y+52,6),
                   waterfall(12+3*index,'RTX Bonsai · earlier middle only',case['traces']['Bonsai'],6,y+52,6),
                   waterfall(30+index,'RTX Bonsai · first endpoint run',case['visual_anchor_trace'],12,y+52,6),
                   waterfall(70+index,'RTX Bonsai · example abstention',case['flat_trace'],18,y+52,6)]
    return {'id':None,'uid':UID,'title':'Video review · RTX Bonsai and Luna',
            'editable':False,'schemaVersion':39,'version':3,'timezone':'America/Los_Angeles',
            'tags':['video','manual-comparison'],'time':{'from':'now-24h','to':'now'},
            'links':[{'title':'Live video processing','type':'link','url':PROGRESS}],
            'panels':panels}


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    view=dashboard(**json.loads(args.review.read_bytes()))
    manifest={'apiVersion':'v1','kind':'ConfigMap',
              'metadata':{'name':'grafana-dashboard-video-bonsai-luna-review','namespace':'monitoring',
                          'labels':{'grafana_dashboard':'1'},'annotations':{'grafana_folder':'Homelab'}},
              'data':{UID+'.json':json.dumps(view,indent=2)}}
    args.output.write_text(yaml.safe_dump(manifest,sort_keys=False))


if __name__=='__main__':
    main()
