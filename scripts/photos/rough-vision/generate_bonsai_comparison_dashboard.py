"""Generate the manual saved-video comparison dashboard from reviewed Tempo evidence."""
import argparse
from html import escape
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


def dashboard(cases: list[dict]) -> dict:
    """Show manually reviewed, matched-input results and earlier trace context."""
    if [case['case'] for case in cases] != [1,2,3]:
        raise ValueError('three_reviewed_cases_required')
    summary = [
        '**Same three non-cricket videos, same inputs for both models.** The matched runs used the same '
        'instruction, JSON schema, saved Luna endpoint descriptions, and ordered first, middle and last image groups. '
        'The instruction asks for “no clear change” when the images do not establish one.',
        '',
        '| Case | Tuned RTX Bonsai | Tuned Luna | Frame review |',
        '| --- | ---: | ---: | --- |',
    ]
    for case in cases:
        summary.append(f"| {case['name']} | {case['direct_trace']['request_seconds']:.2f} s | "
                       f"{case['tuned_trace']['request_seconds']:.2f} s | {case['direct_finding']} |")
    summary += [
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
    ]
    panels=[text_panel(1,'RTX Bonsai first · prompt and frame review', '\n'.join(summary),0,12)]
    for index,case in enumerate(cases):
        y=12+56*index
        start,end=case['middle_seconds']
        tuned = case['tuned_answer']
        comparisons = [
            f"- **{pair['start']:.2f}–{pair['end']:.2f} s** {markdown_text(pair['change'])}"
            for pair in tuned['comparisons']
        ]
        direct = case['direct_answer']
        direct_pairs = [
            f"- **{pair['start']:.2f}–{pair['end']:.2f} s** {markdown_text(pair['change'])}"
            for pair in direct['comparisons']
        ]
        notes=(f"**Tuned RTX Bonsai** {markdown_text(direct['description'])}\n\n"
               + '\n'.join(direct_pairs) + '\n\n'
               + f"**Tuned Luna** {markdown_text(tuned['description'])}\n\n"
               + '\n'.join(comparisons) + '\n\n'
               + (f"**Uncertainty** {markdown_text(tuned['uncertainty'])}\n\n" if tuned['uncertainty'] else '')
               + f"**Earlier middle witness {start:.2f}–{end:.2f} seconds**\n\n"
               f"**Frame review.** {case['witness']}\n\n"
               + output_notes('RTX Bonsai (matched)',case['matched_answers']['Bonsai'])+'\n\n'
               + output_notes('Luna (matched)',case['matched_answers']['Luna'])+'\n\n'
               + f"**Earlier RTX Bonsai with endpoint images.** {markdown_text(case['visual_anchor_change'])}\n")
        panels += [text_panel(10+3*index,case['name'],notes,y,26),
                   waterfall(60+index,'RTX Bonsai · tuned',case['direct_trace'],0,y+26,8),
                   waterfall(50+index,'Luna · tuned',case['tuned_trace'],8,y+26,8),
                   waterfall(70+index,'RTX Bonsai · example abstention',case['flat_trace'],16,y+26,8),
                   waterfall(40+2*index,'RTX Bonsai · matched',case['matched_traces']['Bonsai'],0,y+36,8),
                   waterfall(41+2*index,'Luna · matched',case['matched_traces']['Luna'],8,y+36,8),
                   waterfall(30+index,'RTX Bonsai · first endpoint run',case['visual_anchor_trace'],16,y+36,8),
                   waterfall(11+3*index,'Luna · earlier middle only',case['traces']['Luna'],0,y+46),
                   waterfall(12+3*index,'RTX Bonsai · earlier middle only',case['traces']['Bonsai'],12,y+46)]
    return {'id':None,'uid':UID,'title':'Video review · RTX Bonsai and Luna',
            'editable':False,'schemaVersion':39,'version':2,'timezone':'America/Los_Angeles',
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
