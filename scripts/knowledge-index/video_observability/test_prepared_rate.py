"""Synthetic complete/partial source windows and independently stale clocks."""
import pytest
from .prepared_rate import load


def fixture():
    return {'schema':'native-prepared-source-flow-v1','observed':500,'window_start':200,'window_end':500,
            'window_seconds':300,'coverage_started':100,'coverage':'complete','state':'known',
            'prepared_sources':3,'prepared_sources_per_minute':.6,'observed_qualifying_sources':3,
            'ambiguous_closures':0,'excluded_closures':2,'reasons':[]}


def test_complete_source_rate_not_queue_or_lower_bound():
    value=load(fixture(),lambda:510)
    assert value['rates']['sources']==.01
    assert value['observed']==500 and value['captured']==510
    zero=fixture();zero.update(prepared_sources=0,prepared_sources_per_minute=0,observed_qualifying_sources=0)
    assert load(zero,lambda:510)['rates']['sources']==0


def test_partial_never_promotes_lower_bound_to_rate():
    value=fixture();value.update(coverage='partial',state='unknown',coverage_started=400,
        prepared_sources=None,prepared_sources_per_minute=None,reasons=['initial_window'])
    result=load(value,lambda:510)
    assert result['state']=='prepared_source_partial' and 'rates' not in result
    assert result['items']['observed_qualifying_sources']==3


@pytest.mark.parametrize('change',[{'prepared_sources_per_minute':1}, {'ambiguous_closures':1},
    {'coverage_started':300},{'observed':501},{'window_seconds':299}, {'prepared_sources':True},
    {'prepared_sources_per_minute':float('nan')}, {'reasons':['missing_receipt']}])
def test_inconsistent_complete_windows_fail(change):
    value=fixture();value.update(change)
    assert load(value,lambda:510)=={'reason':'invalid'}


def test_unknown_rate_requires_null_and_stale_does_not_renew():
    value=fixture();value.update(coverage='unknown',state='unknown')
    assert load(value,lambda:510)=={'reason':'invalid'}
    value.update(prepared_sources=None,prepared_sources_per_minute=None,reasons=['missing_receipt'])
    assert load(value,lambda:510)['state']=='prepared_source_uncertain'
    assert load(fixture(),lambda:531)['reason']=='stale'
    assert 'rates' not in load(fixture(),lambda:531)
    assert load(fixture(),lambda:499)=={'reason':'invalid'}
    assert load(None,lambda:510)=={'reason':'not_provided'}


def test_rate_clock_is_independent_of_fresh_ready_depth(tmp_path):
    import json
    from .flow_metrics import load as project
    path=tmp_path/'progress.json'
    native={'role':'source-preparation','observed':540,'phase':'preparing_independent_sources',
            'active_workers':2,'ready_observed':540,'ready_claimable_sources':1,'prepared_source_flow':fixture()}
    path.write_text(json.dumps(native))
    data=project({'flow_preparation_progress':str(path)},None,540)
    assert data[('ready','library')]['reason']=='fresh'
    assert data[('prepared_source_arrivals','mac-cpu')]['reason']=='stale'
    assert 'rates' not in data[('prepared_source_arrivals','mac-cpu')]
    native['prepared_source_flow']['observed']=540
    native['prepared_source_flow']['window_end']=540
    native['prepared_source_flow']['window_start']=240
    native['ready_observed']=500
    path.write_text(json.dumps(native));data=project({'flow_preparation_progress':str(path)},None,540)
    assert data[('ready','library')]['reason']=='stale'
    assert data[('prepared_source_arrivals','mac-cpu')]['rates']['sources']==.01


@pytest.mark.parametrize('binding',['flow_preparation_progress','pipeline_feeder_progress'])
def test_whole_loader_wrong_role_or_serial_cannot_publish_rate(tmp_path,binding):
    import json
    from .flow_metrics import load as project
    path=tmp_path/'progress.json'
    path.write_text(json.dumps({'role':'different-service','observed':510,'phase':'reading',
                               'prepared_source_flow':fixture()}))
    value=project({binding:str(path)},None,510)[('prepared_source_arrivals','mac-cpu')]
    assert value['reason'] in ('invalid','not_provided')
    assert 'rates' not in value


@pytest.mark.parametrize('change',[{'schema':'different-producer'}, {'observed':None},
    {'excluded_closures':-1},{'coverage':'invalid'},{'state':'invalid'},
    {'reasons':'not-a-list'},{'reasons':[None]}])
def test_malformed_source_contract_is_not_a_rate(change):
    value=fixture();value.update(change)
    assert load(value,lambda:510)=={'reason':'invalid'}
