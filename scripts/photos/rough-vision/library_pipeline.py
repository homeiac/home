"""Declared stages for the live library rollout and its host overview."""
from copy import deepcopy

PROFILE = 'general-daft-library-v1'
CURRENT_ETA_SOURCE = {'type': 'prometheus', 'uid': 'photo-library-eta-now'}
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


def live(name: str, labels: str = '') -> str:
    from generate_health_dashboard import metric

    return metric(name, labels).replace('profile=~"$profile"', f'profile="{PROFILE}"')


def video_count(selector: str = '', offset: str = '') -> str:
    total = f'sum({live("videos")}{offset})'
    if not selector:
        return total
    return f'(sum({live("videos", selector)}{offset}) or (0 * {total}))'


def queue_gate(offset: str = '', at: str = 'time()') -> str:
    from generate_health_dashboard import BASE

    def series(name: str) -> str:
        return f'max(video_enrichment_health_{name}{{{BASE}}}{offset})'
    stamp = f'({series("queue_observed_timestamp_seconds")} or {series("observed_timestamp_seconds")})'
    up = f'({series("queue_up")} or {series("up")})'
    return f' and on() ({stamp} > {at}-120 and {stamp} <= {at}+5 and {up} == 1)'


def eta_query() -> str:
    """The same query is pinned in both panels and the current-time endpoint."""
    current_queue = queue_gate()
    runnable = video_count('state=~"pending|running"') + current_queue
    complete = 'state="complete"'
    past = video_count(complete, ' offset 15m') + queue_gate(' offset 15m', 'time()-900')
    saved_in_window = f'(({video_count(complete) + current_queue}) - ({past}))'
    return f'((900 * ({runnable})) / ({saved_in_window} > 0)) or (({runnable}) == 0)'


def add(dashboard: dict, stat_panel, detail: bool = True) -> dict:
    """Put the same library executive summary on both existing dashboards."""
    from generate_health_dashboard import GATE
    from rough_dashboard import panels as rough_panels

    row = {'id':24200,'type':'row','title':'Executive summary · library rough indexing',
           'collapsed':False,'gridPos':{'x':0,'y':0,'w':24,'h':1},'panels':[]}
    current_queue = queue_gate()
    complete = 'state="complete"'
    eta = stat_panel(
        24212,'Current runnable queue ETA',[(eta_query(),'')],0,1,4,4,'stat',unit='s',
        description=('Current estimate based on whole videos saved in the last 15 minutes, '
                     'regardless of the dashboard time range. Videos that need source prep are counted separately. '
                     'Unavailable when metrics are stale or no net new videos were saved.'))
    eta['datasource'] = CURRENT_ETA_SOURCE.copy()
    eta['targets'][0].update(datasource=CURRENT_ETA_SOURCE.copy(), instant=True, range=False)
    overview = [row, eta]
    for panel_id, title, selector, x, width in (
            (24201, 'Videos registered', '', 4, 3),
            (24202, 'Whole videos saved', complete, 7, 4),
            (24210, 'Videos remaining', 'state!="complete"', 11, 4),
            (24203, 'Waiting for preparation', 'state="pending"', 15, 3),
            (24204, 'Videos processing', 'state="running"', 18, 3),
            (24205, 'Needs source prep', 'state="blocked"', 21, 3)):
        overview.append(stat_panel(panel_id,title,[(video_count(selector)+current_queue,title)],x,1,
                                   width,4,'stat',unit='locale',
                                   description='Unique videos. Remaining includes videos that need source prep.'))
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
    blockers = stat_panel(24211,'Why videos need source prep',
                          [(live('library_video_queue_reasons')+GATE,'')],
                          0,21,24,7,'table',description='Reasons videos need more source preparation before rough indexing can continue.')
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


if __name__ == '__main__':
    print(eta_query())
