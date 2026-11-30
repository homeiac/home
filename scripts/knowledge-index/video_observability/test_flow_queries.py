"""Emit real PromQL fixtures for Canvas bindings, including mixed reporters."""

from .flow_dashboard import build


def query_fixtures():
    queries={t['legendFormat']:t['expr'].replace('$instance','.*') for panel in build()['panels'] for t in panel['targets']}
    common='scope="household_library",stage="temporal_evidence",job="node"'
    def series(name, instance, value, extra=''):
        return {'series':f'knowledge_index_video_{name}{{{common},instance="{instance}"{extra}}}', 'values':f'{value}x10'}
    comp=',component="ready",node="mac-cpu"'
    worker=',component="compute",node="mac-cpu"'
    fresh=[series('exporter_timestamp_seconds','new',600),
           series('flow_observed_timestamp_seconds','new',600,comp),
           series('flow_observation_available','new',1,comp+',reason="fresh"'),
           series('flow_capture_timestamp_seconds','new',600,comp),
           series('flow_items','new',0,comp+',kind="runnable_chunks"'),
           series('flow_observed_timestamp_seconds','new',600,worker),
           series('flow_observation_available','new',1,worker+',reason="fresh"'),
           series('flow_capture_timestamp_seconds','new',600,worker),
           series('flow_items','new',10,worker+',kind="active_processes"')]
    def test(name, samples, expected):
        return {'name':name,'interval':'1m','input_series':samples,'promql_expr_test':[
            {'expr':queries[key],'eval_time':'10m','exp_samples':[{'labels':'{}','value':value}]}
            for key,value in expected.items()]}
    cases=[test('zero ready and ten busy is just observed data',fresh,{'Runnable chunks':0,'Mac processes':10}),
           test('missing remote node stays unknown',fresh,{'PVE · VM107 processes':-1})]
    phase_samples=fresh+[series('flow_state_code','new',8,worker+',phase_schema="video-flow-phase-v1"')]
    cases.append(test('fresh working phase remains visible',phase_samples,{'Mac phase':8}))
    cases.append(test('ambiguous phase remains unknown',phase_samples+[series('flow_state_code','new',0,worker+',phase_schema="video-flow-phase-v1",observation="conflicting"')],{'Mac phase':-1}))
    cases.append(test('queue lock cannot hide independent flow or revive old queue count',fresh+[series('queue_observation_available','new',0,',reason="queue_read_locked"'),series('eligible','new',4483)],{'Registered videos':-5,'Mac processes':10}))
    captured=[{**x,'values':('585x10' if 'exporter_timestamp' in x['series'] or 'flow_capture_timestamp' in x['series'] else '565x10' if 'flow_observed_timestamp' in x['series'] else x['values'])} for x in fresh]
    cases.append(test('healthy delivery retains original 35 second observed age',captured,{'Runnable chunks':0,'Mac processes':10}))
    def clocks(report,producer):
        return [{**x,'values':(f'{report}x10' if 'exporter_timestamp' in x['series'] or 'flow_capture_timestamp' in x['series'] else f'{producer}x10' if 'flow_observed_timestamp' in x['series'] else x['values'])} for x in fresh]
    cases.append(test('producer stale at capture remains unavailable',clocks(585,550),{'Mac processes':-1}))
    cases.append(test('reporter stalled beyond derived delivery bound',clocks(544,540),{'Mac processes':-1}))
    cases.append(test('future producer cannot borrow reporter capture',clocks(590,591),{'Mac processes':-1}))
    cases.append(test('future reporter is rejected',clocks(601,590),{'Mac processes':-1}))
    missed=clocks(559,550)
    for x in missed:x['values']=x['values'].replace('x10','x559')
    case=test('missed scrape exceeds 40s even within report bound',missed,{'Mac processes':-1});case['interval']='1s';cases.append(case)
    capture_future=[{**x,'values':'601x10'} if 'flow_capture_timestamp' in x['series'] else x for x in fresh]
    cases.append(test('capture cannot occur after publication',capture_future,{'Mac processes':-1}))
    old_capture=[{**x,'values':'540x10'} if 'flow_capture_timestamp' in x['series'] or 'flow_observed_timestamp' in x['series'] else x for x in fresh]
    cases.append(test('new reporter cannot renew old capture',old_capture,{'Mac processes':-1}))
    boundary=clocks(585,515)
    boundary=[{**x,'values':'545x10'} if 'flow_capture_timestamp' in x['series'] else x for x in boundary]
    cases.append(test('maximum85s sourceage is bounded observed data',boundary,{'Mac processes':10}))
    old=[series('flow_capture_timestamp_seconds','old',600,comp),
         series('exporter_timestamp_seconds','old',600),
         series('flow_observed_timestamp_seconds','old',550,comp),
         series('flow_observation_available','old',1,comp+',reason="fresh"'),
         series('flow_items','old',9,comp+',kind="runnable_chunks"')]
    cases.append(test('stale9 cannot borrow another reporters fresh0 clock',fresh+old,{'Runnable chunks':0}))
    old[2]=series('flow_observed_timestamp_seconds','old',600,comp)
    old[3]=series('flow_observation_available','old',0,comp+',reason="invalid"')
    cases.append(test('invalid9 cannot borrow another reporters availability',fresh+old,{'Runnable chunks':0}))
    old[3]=series('flow_observation_available','old',1,comp+',reason="fresh"')
    old[1]=series('exporter_timestamp_seconds','old',400)
    cases.append(test('old9 cannot borrow another reporters exporter',fresh+old,{'Runnable chunks':0}))
    stale=[{**x,'values':'550x10'} if 'flow_observed_timestamp' in x['series'] else x for x in fresh]
    cases.append(test('fresh exporter and stale producer is unknown',stale,{'Runnable chunks':-1,'Mac processes':-1}))
    held=fresh[:3]+[series('flow_items','new',9,comp+',kind="held_sources"')]
    cases.append(test('held rows cannot fill runnable buffer',held,{'Runnable chunks':-1}))
    physical=',component="preparation_control",node="still-fawn-host/cpu"'
    lane=[series('exporter_timestamp_seconds','new',600),
          series('flow_observed_timestamp_seconds','new',590,physical),
          series('flow_capture_timestamp_seconds','new',595,physical),
          series('flow_observation_available','new',1,physical+',reason="fresh"'),
          series('flow_state_code','new',19,physical+',phase_schema="video-flow-phase-v1"')]
    cases.append(test('bound lane retry never manufactures a service process',lane,{'Still-fawn · host phase':-7,'Still-fawn · host processes':-1,'Still-fawn · host seen':10}))
    stale_service=',component="remote_service",node="still-fawn-host/cpu"'
    old_service=[series('flow_observed_timestamp_seconds','new',550,stale_service),
        series('flow_capture_timestamp_seconds','new',595,stale_service),
        series('flow_observation_available','new',1,stale_service+',reason="fresh"'),
        series('flow_state_code','new',22,stale_service+',phase_schema="video-flow-phase-v1"')]
    cases.append(test('retry phase keeps its own clock despite older OS observation',lane+old_service,{'Still-fawn · host phase':-7,'Still-fawn · host processes':-1,'Still-fawn · host seen':10}))
    lane=list(lane)
    lane[1]=series('flow_observed_timestamp_seconds','new',550,physical)
    cases.append(test('stale controller cannot supply current lane retry',lane,{'Still-fawn · host phase':-1,'Still-fawn · host processes':-1,'Still-fawn · host seen':-1}))
    initial=',component="preparation_initial",node="mac-cpu"'
    base_initial=[series('exporter_timestamp_seconds','new',600),
        series('flow_observed_timestamp_seconds','new',590,initial),
        series('flow_capture_timestamp_seconds','new',595,initial),
        series('flow_observation_available','new',1,initial+',reason="fresh"'),
        series('flow_items','new',100,initial+',kind="planned_target_bytes"'),
        series('flow_items','new',0,initial+',kind="observed_range_sources"'),
        series('flow_items','new',1,initial+',kind="scope_sources"')]
    for code,sentinel in ((33,-8),(34,-9),(35,-10),(36,-11)):
        samples=base_initial+[series('flow_state_code','new',code,initial+',phase_schema="video-flow-phase-v1"')]
        cases.append(test('typed initial state '+str(code)+' is never byte zero',samples,{'Staged bytes mac-cpu':sentinel,'Verified bytes mac-cpu':sentinel,'Target bytes mac-cpu':100,'Byte snapshot age mac-cpu':sentinel,'Source observations mac-cpu':0,'Initial-source observation age':10}))
    expired=[{**v,'values':'550x10'} if 'flow_observed_timestamp' in v['series'] else v for v in base_initial]
    expired.append(series('flow_state_code','new',33,initial+',phase_schema="video-flow-phase-v1"'))
    cases.append(test('old child state cannot borrow fresh parent',expired+fresh,{'Staged bytes mac-cpu':-1,'Verified bytes mac-cpu':-1,'Byte snapshot age mac-cpu':-1,'Initial-source observation age':50}))
    byte=',component="preparation_bytes",node="mac-cpu"'
    proved=[series('exporter_timestamp_seconds','new',600),series('flow_observation_available','new',1,byte+',reason="verified_snapshot"'),
        series('flow_items','new',1,byte+',kind="sources"'),series('flow_items','new',1,byte+',kind="observed_sources"'),
        series('flow_items','new',40,byte+',kind="verified_prefix_bytes"')]
    cases.append(test('initial state N A requires every scoped proof',proved,{'Initial-source state':-12,'Initial-source observation age':-12,'Verified bytes mac-cpu':40}))
    partial_other=[series('exporter_timestamp_seconds','other',600),series('flow_observation_available','other',1,byte+',reason="verified_snapshot"'),
        series('flow_items','other',1,byte+',kind="sources"'),series('flow_items','other',0,byte+',kind="observed_sources"')]
    cases.append(test('N A never borrows another reporters complete proof set',proved+partial_other,{'Initial-source state':-1}))
    prep=',component="preparation",node="library"'
    empty_prep=[series('exporter_timestamp_seconds','new',600),series('flow_observed_timestamp_seconds','new',590,prep),
        series('flow_capture_timestamp_seconds','new',595,prep),series('flow_observation_available','new',1,prep+',reason="fresh"'),
        series('flow_items','new',0,prep+',kind="active_processes"'),series('flow_state_code','new',0,prep+',phase_schema="video-flow-phase-v1"')]
    cases.append(test('process zero does not manufacture an empty byte scope',empty_prep,{'Staged bytes mac-cpu':-1,'Verified bytes mac-cpu':-1,'Initial-source state':-1}))
    empty_working=empty_prep[:-1]+[series('flow_state_code','new',8,prep+',phase_schema="video-flow-phase-v1"')]
    cases.append(test('working zero is not an N A excuse for missing proof',empty_working,{'Staged bytes mac-cpu':-1,'Verified bytes mac-cpu':-1}))
    return {'rule_files':[],'tests':cases}


if __name__=='__main__':
    import yaml
    print(yaml.safe_dump(query_fixtures(),sort_keys=False))
