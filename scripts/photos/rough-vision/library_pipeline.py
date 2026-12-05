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


def emit_topology(emit) -> None:
    """Emit declarations independently of spans, attempts or saved examples."""
    for index, (identifier, title) in enumerate(NODES):
        row, column = divmod(index, 2)
        if row % 2:
            column = 1 - column
        emit('pipeline_node', 1, profile=PROFILE, id=identifier, title=title,
             subtitle='Pipeline stage', fixedX=column * 290 - 145,
             fixedY=row * 96 - 240, nodeRadius=18)
    for source, target in EDGES:
        emit('pipeline_edge', 1, profile=PROFILE, id=f'{source}-{target}',
             source=source, target=target)


def add(dashboard: dict, stat_panel) -> None:
    """Reuse the existing Node Graph and consolidated host panel on Video Processing."""
    from generate_health_dashboard import GATE, dashboard as health_dashboard, metric
    from rough_dashboard import panels as rough_panels

    def live(name: str, labels: str = '') -> str:
        return metric(name, labels).replace('profile=~"$profile"', f'profile="{PROFILE}"')

    row = {'id':24200,'type':'row','title':'Library rough indexing · live rollout',
           'collapsed':False,'gridPos':{'x':0,'y':0,'w':24,'h':1},'panels':[]}
    overview = [row]
    for index, (title, state) in enumerate((
            ('Videos registered', None), ('Whole videos saved', 'complete'),
            ('Waiting for preparation', 'pending'), ('Videos processing', 'running'),
            ('Blocked videos', 'blocked'))):
        selected = live('videos', f'state="{state}"' if state else '')
        total = f'sum({live("videos")})'
        query = f'(sum({selected}) or (0 * {total}))' if state else total
        overview.append(stat_panel(24201+index,title,[(query+GATE,title)],index*4,1,
                                   4,4,'stat',description='Unique videos in this library rollout.'))
    host = deepcopy(next(p for p in health_dashboard()['panels'] if p['id'] == 8))
    host['id'] = 24206
    host['gridPos'] = {'x':0,'y':5,'w':24,'h':7}
    host['targets'][0]['expr'] = host['targets'][0]['expr'].replace(
        'profile=~"$profile"', f'profile="{PROFILE}"')
    overview.append(host)
    claims = stat_panel(24208,'Tasks saved per minute by host',
                        [(live('library_host_tasks_saved_per_minute') + GATE,'{{physical_host}}')],
                        0,12,24,8,'timeseries',unit='suffix: tasks/min',
                        description=('Rolling 15-minute average. Piglet saves clip and summary tasks. '
                                     'Mac saves pose and tracking preparations for matching library video versions. '
                                     'Still-Fawn shows zero when it has no completed tasks. '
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
                       0,20,24,8,'timeseries',unit='suffix: videos',
                       description=('Each video is credited once to the host that ran and saved its final '
                                    'summary. Clip, pose and tracking work has its own task chart.'))
    saved['fieldConfig']['defaults']['custom']['lineInterpolation'] = 'stepAfter'
    saved['fieldConfig']['overrides'] = deepcopy(claims['fieldConfig']['overrides'])
    overview.append(saved)
    graph = deepcopy(next(p for p in rough_panels(detail=True)[0] if p['id'] == 24009))
    graph.update(id=24207,title='How library rough indexing works',
                 gridPos={'x':0,'y':28,'w':24,'h':24},
                 description=('Declared workflow for all library videos. This graph stays the same '
                              'when you select an individual execution trace. Saved evidence and '
                              'compatible extra details are used where available.'))
    for target, series in zip(graph['targets'], ('pipeline_node','pipeline_edge')):
        target['expr'] = live(series)
    overview.append(graph)
    for panel in dashboard['panels']:
        panel['gridPos']['y'] += 52
    dashboard['panels'] = overview + dashboard['panels']
