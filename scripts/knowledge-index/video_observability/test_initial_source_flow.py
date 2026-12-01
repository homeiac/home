"""Initial lifecycle is not retained-byte evidence or a process count."""
import json
from pathlib import Path
import pytest
from . import native_routes,flow_metrics
from .test_native_routes import mac_fixture,save


def initial_fixture(root,phase='reading_extent',stamp=100):
    folder=mac_fixture(root)
    (folder/'ranges.json').unlink();(folder/'selected.json').unlink()
    pool=root/'stage-feeder/preparation-pool.json';value=json.loads(pool.read_text())
    row=value['jobs']['a'];row['token']='attempt-A';save(pool,value)
    cfg=Path(row['root'])/'config.json';config=json.loads(cfg.read_text());config['supervisor_attempt']='attempt-A';save(cfg,config)
    progress=Path(row['root'])/'progress.json'
    if phase is not None:save(progress,{'supervisor_attempt':'attempt-A','observed':stamp,'phase':phase,'source_offset':8388608,'target_bytes':999})
    return pool,cfg,progress


@pytest.mark.parametrize('phase,expected',[('reading_extent','initial_reading'),('waiting_for_native_metadata','initial_metadata_wait')])
def test_explicit_phase_does_not_create_verified_bytes(tmp_path,phase,expected):
    initial_fixture(tmp_path,phase)
    value=native_routes.mac(tmp_path,110)
    assert value['reason']=='not_provided' and 'items' not in value
    assert value['_initial']['phase']==expected and value['_initial']['observed']==100
    assert value['_initial']['counts']['planned_target_bytes']==100  # Version plan, not retained target_bytes999.
    assert value['_initial']['counts']['observed_range_sources']==0
    assert 'verified_prefix_bytes' not in json.dumps(value)


def project(root,now,monkeypatch):
    selection=(root/'missing.plist',b'',None,None,root/'missing-config.json',b'',{'source_host':'root@pumped-piglet.maas'},None,root)
    monkeypatch.setattr(flow_metrics,'selected_source',lambda _:selection)
    return flow_metrics.load({'source_policy_launch_agent':'synthetic-selector'},None,now)[('preparation_initial','mac-cpu')]


def test_dispatched_child_uses_original_dispatch_and_expires(tmp_path,monkeypatch):
    initial_fixture(tmp_path,None)
    value=project(tmp_path,110,monkeypatch)
    assert value['state']=='initial_dispatched' and value['observed']==90 and value['captured']==110
    assert value['items']['awaiting_progress_sources']==1
    old=project(tmp_path,121,monkeypatch)
    assert old['reason']=='stale' and old['items']=={} and old['observed']==90


def test_child_clock_is_independent_of_current_pool_read(tmp_path,monkeypatch):
    initial_fixture(tmp_path,stamp=79)
    value=project(tmp_path,110,monkeypatch)
    assert value['reason']=='stale' and value['observed']==79 and value['items']=={}


@pytest.mark.parametrize('change',['config_token','progress_token','unknown_phase','future_clock','invalid_clock','nan_clock','malformed'])
def test_unbound_or_unmapped_child_cannot_mask_missing_proof(tmp_path,change):
    _,cfg,progress=initial_fixture(tmp_path)
    if change=='config_token':v=json.loads(cfg.read_text());v['supervisor_attempt']='other';save(cfg,v)
    elif change=='malformed':progress.write_text('{')
    else:
        v=json.loads(progress.read_text())
        if change=='progress_token':v['supervisor_attempt']='other'
        elif change=='unknown_phase':v['phase']='unregistered_phase'
        elif change=='future_clock':v['observed']=111
        elif change=='nan_clock':v['observed']=float('nan')
        else:v['observed']=True
        save(progress,v)
    value=native_routes.mac(tmp_path,110)
    assert value['_initial']=={'reason':'invalid'} and 'items' not in value


def test_mixed_initial_states_keep_counts_and_earliest_clock():
    result=native_routes.initial_group([{'observed':100,'phase':'initial_reading'},
        {'observed':99,'phase':'initial_dispatched'}],300,3,1)
    assert result['phase']=='initial_mixed' and result['observed']==99
    assert result['counts']['first_extent_sources']==1 and result['counts']['awaiting_progress_sources']==1
    assert native_routes.initial_group([],300,3,3)=={'reason':'not_provided'}


def test_loader_maps_initial_source_phase_without_fake_byte_zero(tmp_path,monkeypatch):
    initial_fixture(tmp_path)
    value=project(tmp_path,110,monkeypatch)
    assert value['reason']=='fresh' and value['state']=='initial_reading'
    assert value['items']['initial_sources']==1
    assert not any('prefix_bytes' in key for key in value['items'])
