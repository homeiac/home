"""Emit real PromQL fixtures for Canvas bindings, including mixed reporters."""

from .flow_dashboard import build


def query_fixtures():
    queries={t['legendFormat']:t['expr'].replace('$instance','.*') for t in build()['panels'][0]['targets']}
    common='scope="household_library",stage="temporal_evidence",job="node"'
    def series(name, instance, value, extra=''):
        return {'series':f'knowledge_index_video_{name}{{{common},instance="{instance}"{extra}}}', 'values':f'{value}x10'}
    comp=',component="ready",node="mac-cpu"'
    worker=',component="compute",node="mac-cpu"'
    fresh=[series('exporter_timestamp_seconds','new',600),
           series('flow_observed_timestamp_seconds','new',600,comp),
           series('flow_observation_available','new',1,comp+',reason="fresh"'),
           series('flow_items','new',0,comp+',kind="runnable_chunks"'),
           series('flow_observed_timestamp_seconds','new',600,worker),
           series('flow_observation_available','new',1,worker+',reason="fresh"'),
           series('flow_items','new',10,worker+',kind="active_processes"')]
    def test(name, samples, expected):
        return {'name':name,'interval':'1m','input_series':samples,'promql_expr_test':[
            {'expr':queries[key],'eval_time':'10m','exp_samples':[{'labels':'{}','value':value}]}
            for key,value in expected.items()]}
    cases=[test('zero ready and ten busy is just observed data',fresh,{'Runnable chunks':0,'Mac processes':10}),
           test('missing remote node stays unknown',fresh,{'PVE · VM107 processes':-1})]
    phase_samples=fresh+[series('flow_state','new',1,worker+',state="extracting"')]
    cases.append(test('fresh working phase remains visible',phase_samples,{'Mac phase':8}))
    cases.append(test('ambiguous phase remains unknown',phase_samples+[series('flow_state','new',1,worker+',state="idle"')],{'Mac phase':-1}))
    cases.append(test('queue lock cannot hide independent flow or revive old queue count',fresh+[series('queue_observation_available','new',0,',reason="queue_read_locked"'),series('eligible','new',4483)],{'Registered videos':-5,'Mac processes':10}))
    old=[series('exporter_timestamp_seconds','old',600),
         series('flow_observed_timestamp_seconds','old',550,comp),
         series('flow_observation_available','old',1,comp+',reason="fresh"'),
         series('flow_items','old',9,comp+',kind="runnable_chunks"')]
    cases.append(test('stale9 cannot borrow another reporters fresh0 clock',fresh+old,{'Runnable chunks':0}))
    old[1]=series('flow_observed_timestamp_seconds','old',600,comp)
    old[2]=series('flow_observation_available','old',0,comp+',reason="invalid"')
    cases.append(test('invalid9 cannot borrow another reporters availability',fresh+old,{'Runnable chunks':0}))
    old[2]=series('flow_observation_available','old',1,comp+',reason="fresh"')
    old[0]=series('exporter_timestamp_seconds','old',400)
    cases.append(test('old9 cannot borrow another reporters exporter',fresh+old,{'Runnable chunks':0}))
    stale=[{**x,'values':'550x10'} if 'flow_observed_timestamp' in x['series'] else x for x in fresh]
    cases.append(test('fresh exporter and stale producer is unknown',stale,{'Runnable chunks':-1,'Mac processes':-1}))
    held=fresh[:3]+[series('flow_items','new',9,comp+',kind="held_sources"')]
    cases.append(test('held rows cannot fill runnable buffer',held,{'Runnable chunks':-1}))
    return {'rule_files':[],'tests':cases}


if __name__=='__main__':
    import yaml
    print(yaml.safe_dump(query_fixtures(),sort_keys=False))
