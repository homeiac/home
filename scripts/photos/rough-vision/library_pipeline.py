"""Declared stages for the live library rollout and its host overview."""
from copy import deepcopy

PROFILE = 'general-daft-library-v1'
NODES = (
    ('source', 'Check the video'),
    ('frames', 'Read saved frames'),
    ('pose', 'Use saved body positions'),
    ('tracking', 'Follow people when tracks exist'),
    ('clips', 'Make short clips'),
    ('context', 'Gather saved context'),
    ('describe', 'Describe each clip'),
    ('decision', 'Decide what extra details fit'),
    ('specialist', 'Add compatible details'),
    ('summary', 'Summarize the video'),
    ('save', 'Save the results'),
)
EDGES = (
    ('source','frames'), ('source','context'), ('frames','pose'), ('pose','tracking'),
    ('tracking','clips'), ('clips','describe'), ('context','describe'),
    ('describe','decision'), ('decision','specialist'), ('decision','summary'),
    ('specialist','summary'), ('summary','save'),
)


def emit_topology(emit, states: dict | None = None) -> None:
    """Pair the declared graph with fresh status from the workload queue."""
    palette = {'Running':'#3274d9','Queued':'#e0b400','Recently saved':'#299c46',
               'Waiting':'#808080','Optional':'#9170b8','Blocked':'#e02f44'}
    for index, (identifier, title) in enumerate(NODES):
        row, column = divmod(index, 2)
        if row % 2:
            column = 1 - column
        state = (states or {}).get(identifier,'Waiting')
        emit('pipeline_node', 1, profile=PROFILE, id=identifier, title=title,
             subtitle=state, color=palette[state], fixedX=column * 290 - 145,
             fixedY=row * 96 - 240, nodeRadius=18)
    for source, target in EDGES:
        emit('pipeline_edge', 1, profile=PROFILE, id=f'{source}-{target}',
             source=source, target=target)


def add(dashboard: dict, stat_panel, detail: bool = True) -> dict:
    """Put the same library executive summary on both existing dashboards."""
    from generate_health_dashboard import GATE, metric
    from rough_dashboard import panels as rough_panels

    def live(name: str, labels: str = '') -> str:
        return metric(name, labels).replace('profile=~"$profile"', f'profile="{PROFILE}"')

    row = {'id':24200,'type':'row','title':'Executive summary · library rough indexing',
           'collapsed':False,'gridPos':{'x':0,'y':0,'w':24,'h':1},'panels':[]}
    overview = [row]
    for index, (title, state) in enumerate((
            ('Videos registered', None), ('Whole videos saved', 'complete'),
            ('Waiting for preparation', 'pending'), ('Videos processing', 'running'),
            ('Blocked videos', 'blocked'), ('Videos remaining', 'not_complete'))):
        selected = live('videos', 'state!="complete"' if state=='not_complete' else
                        f'state="{state}"' if state else '')
        total = f'sum({live("videos")})'
        query = f'(sum({selected}) or (0 * {total}))' if state else total
        panel_id = 24210 if state=='not_complete' else 24201+index
        column = {'not_complete':2, 'pending':3, 'running':4, 'blocked':5}.get(state,index)
        overview.append(stat_panel(panel_id,title,[(query+GATE,title)],column*4,1,
                                   4,4,'stat',unit='locale',
                                   description='Unique videos. Remaining includes blocked videos.'))
    rate = live('library_stage_tasks_saved_per_minute')+GATE
    host = stat_panel(24206,'Who is doing what · saved tasks/min',[(rate,'')],
                      0,5,24,8,'table',
                      description='Actual saves over the last 15 minutes. Each row identifies one host and step.')
    host['targets'][0].update(instant=True,range=False,format='table')
    host['fieldConfig']['defaults']['decimals']=2
    host['options']={'showHeader':True,'sortBy':[{'displayName':'Host','desc':False}]}
    host['transformations']=[{'id':'organize','options':{
        'excludeByName':{k:True for k in ('Time','__name__','job','instance','profile','hostname')},
        'indexByName':{'physical_host':0,'work':1,'Value':2},
        'renameByName':{'physical_host':'Host','work':'Step','Value':'Tasks/min'},
    }}]
    overview.append(host)
    claims = stat_panel(24208,'Tasks saved per minute by host',
                        [(live('library_host_tasks_saved_per_minute') + GATE,'{{physical_host}}')],
                        0,13,12,8,'timeseries',unit='suffix: tasks/min',
                        description=('Rolling 15-minute average. Piglet saves clip and summary tasks. '
                                     'Mac saves pose and tracking preparations for matching library video versions. '
                                     'Still-Fawn saves rendered clip evidence. '
                                     'Whole-video totals are shown separately above.'))
    claims['fieldConfig']['defaults']['custom']['lineWidth'] = 2
    claims['fieldConfig']['defaults']['custom']['showPoints'] = 'always'
    claims['fieldConfig']['defaults']['decimals'] = 2
    claims['fieldConfig']['overrides'] = [
        {'matcher':{'id':'byName','options':name}, 'properties':[
            {'id':'color','value':{'mode':'fixed','fixedColor':color}},
            {'id':'custom.lineStyle','value':{'fill':style}},
        ]}
        for name, color, style in (
            ('Mac','green','dash'), ('Piglet','blue','solid'), ('Still-Fawn','orange','dot'))
    ]
    overview.append(claims)
    saved = stat_panel(24209,'Total library videos saved by host',
                       [(live('videos_saved_by_host')+GATE,'{{physical_host}}')],
                       12,13,12,8,'timeseries',unit='suffix: videos',
                       description=('Each video is credited once to the host that ran and saved its final '
                                    'summary. Clip, pose and tracking work has its own task chart.'))
    saved['fieldConfig']['defaults']['custom']['lineInterpolation'] = 'stepAfter'
    saved['fieldConfig']['overrides'] = deepcopy(claims['fieldConfig']['overrides'])
    overview.append(saved)
    height = 21
    if not detail:
        for panel in dashboard['panels']:
            panel['gridPos']['y'] += height
        dashboard['panels'] = overview + dashboard['panels']
        return dashboard
    blockers = stat_panel(24211,'What is blocking the remaining videos',
                          [(live('library_video_queue_reasons')+GATE,'')],
                          0,21,24,7,'table',description='Blocked, failed or withheld source videos by reason.')
    blockers['targets'][0].update(instant=True,range=False,format='table')
    blockers['options']={'showHeader':True,'sortBy':[{'displayName':'Videos','desc':True}]}
    blockers['transformations']=[{'id':'organize','options':{
        'excludeByName':{k:True for k in ('Time','__name__','job','instance','profile','state','hostname')},
        'renameByName':{'reason':'Reason','Value':'Videos'},
    }}]
    overview.append(blockers)
    graph = deepcopy(next(p for p in rough_panels(detail=True)[0] if p['id'] == 24009))
    graph.update(id=24207,title='How library rough indexing works',
                 gridPos={'x':0,'y':28,'w':24,'h':24},
                 description=('Live, color-coded status from the library queue and recent saves. '
                              'Blue is running, yellow is queued, green is recently saved, gray is waiting, '
                              'red is blocked and purple is optional. Applies to the whole workload.'))
    for target, series in zip(graph['targets'], ('pipeline_node','pipeline_edge')):
        target['expr'] = live(series)+GATE
    overview.append(graph)
    for panel in dashboard['panels']:
        panel['gridPos']['y'] += 52
    dashboard['panels'] = overview + dashboard['panels']
    return dashboard
