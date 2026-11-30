"""Native snapshot projection counterexamples; no services/media/model calls."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from .flow_metrics import load, render


def pool(tmp_path, **changes):
    value = {'role': 'source-preparation', 'observed': 100, 'phase': 'preparing',
             'active_workers': 2, 'configured_workers': 20,
             'ready_claimable_sources': 0, 'held_ready_sources': 9,
             'claimed_checkpoint_sources': 3}
    value.update(changes)
    value.setdefault('ready_observed',value['observed'])
    path = tmp_path / 'prep.json'; path.write_text(json.dumps(value))
    return {'flow_preparation_progress': str(path)}


def consumer(**changes):
    value = {'observed': 100, 'phase': 'running', 'active_workers': 10,
             'workers': [{'alive': True} for _ in range(10)],
             'publication_observed': 100, 'publication_state': 'active',
             'publication_workers': [{'alive': True}]}
    value.update(changes)
    return value


def test_empty_ready_with_busy_compute_is_not_starvation(tmp_path):
    value = load(pool(tmp_path), consumer(), 110)
    assert value['ready', 'library']['items'] == {'runnable_sources': 0, 'held_sources': 9, 'claimed_sources': 3}
    assert value['compute', 'mac-cpu']['items'] == {'active_processes': 10}
    assert value['compute', 'mac-cpu']['state'] == 'running'
    assert all(v.get('state') != 'starved' for v in value.values())
    assert value['publication', 'mac-cpu']['items'] == {'active_processes': 1}
    assert 'pending_outputs' not in value['publication', 'mac-cpu']['items']


def test_explicit_input_wait_is_coordinator_state_not_waiting_slot_count(tmp_path):
    value = load(pool(tmp_path), consumer(phase='input_wait', workers=[]), 110)
    assert value['compute', 'mac-cpu']['items'] == {'active_processes': 0}
    assert value['compute', 'mac-cpu']['state'] == 'input_wait'
    assert 'configured_workers' not in str(value) and 'waiting_workers' not in str(value)


def test_fresh_reporter_does_not_refresh_old_native_clocks(tmp_path):
    value = load(pool(tmp_path), consumer(publication_observed=130), 131)
    assert value['ready', 'library']['reason'] == 'stale'
    assert value['ready', 'library']['observed'] == 100
    assert not value['compute', 'mac-cpu']['items']
    assert value['publication', 'mac-cpu']['reason'] == 'fresh'
    emitted = {}
    render(value, lambda name, help_text, rows: emitted.setdefault(name, []).extend(rows), {})
    assert all(x[0]['component'] == 'publication' for x in emitted['flow_items'])
    assert emitted['flow_rate_per_second'] == []
    assert all(number >= 0 for rows in emitted.values() for _, number in rows)


def test_raw_serial_ready_is_not_runnable(tmp_path):
    config = pool(tmp_path, role='legacy', ready_sources=10)
    value = load(config, None, 110)
    assert value['ready', 'library']['reason'] == 'invalid'
    config = pool(tmp_path)
    path = Path(config['flow_preparation_progress']); data = json.loads(path.read_text())
    del data['ready_claimable_sources']; data['ready_sources'] = 10
    path.write_text(json.dumps(data))
    assert 'runnable_sources' not in load(config, None, 110)['ready', 'library']['items']


@pytest.mark.parametrize('failure', ('bad_json', 'missing', 'oversize', 'negative', 'boolean', 'future', 'reaped'))
def test_invalid_optional_preparation_preserves_other_observations(tmp_path, failure):
    config = pool(tmp_path)
    path = Path(config['flow_preparation_progress'])
    if failure == 'bad_json': path.write_text('{')
    elif failure == 'missing': path.unlink()
    elif failure == 'oversize': path.write_bytes(b'x' * ((1 << 20) + 1))
    else:
        data = json.loads(path.read_text())
        if failure == 'negative': data['ready_claimable_sources'] = -1
        elif failure == 'boolean': data['active_workers'] = True
        elif failure == 'future': data['observed'] = 111
        else: data['all_reaped'] = True
        path.write_text(json.dumps(data))
    value = load(config, consumer(), 110)
    assert value['compute', 'mac-cpu']['reason'] == 'fresh'
    if failure == 'future':
        assert value['preparation', 'library']['reason'] == 'stale'
        assert value['ready', 'library']['reason'] == 'fresh'
    else: assert any(value[c, 'library']['reason'] == 'invalid' for c in ('preparation', 'ready'))


def test_no_remote_activity_from_completions_or_configured_counts(tmp_path):
    value = load(pool(tmp_path), consumer(), 110)
    for (component, node), measured in value.items():
        if component == 'compute' and node != 'mac-cpu':
            assert measured == {'reason': 'not_provided'}
    assert load({'_observation_overlay_invalid': True}, consumer(), 110)['compute', 'mac-cpu']['reason'] == 'invalid'
    bad = load({}, consumer(publication_workers=[{'alive': 'true'}]), 110)
    assert bad['publication', 'mac-cpu']['reason'] == 'invalid'


def test_reporter_direct_script_import_contract():
    result = subprocess.run([sys.executable, str(Path(__file__).with_name('report.py')), '--help'], capture_output=True, text=True, check=True)
    assert '--observability-config' in result.stdout


def test_existing_serial_source_supports_phase_only(tmp_path):
    path = tmp_path / 'serial.json'
    path.write_text(json.dumps({'observed': 100, 'phase': 'reading_extent', 'ready_sources': 10}))
    value = load({'pipeline_feeder_progress': str(path)}, None, 110)
    assert value['preparation', 'library']['state'] == 'reading_extent'
    assert value['preparation', 'library']['items'] == {}
    assert value['ready', 'library'] == {'reason': 'not_provided'}


def test_bad_consumer_payload_cannot_hide_preparation(tmp_path):
    value = load(pool(tmp_path), 1, 110)
    assert value['preparation', 'library']['reason'] == 'fresh'
    assert value['compute', 'mac-cpu']['reason'] == 'invalid'
    assert value['publication', 'mac-cpu']['reason'] == 'invalid'


def test_native_runnable_chunks_have_own_consumer_clock(tmp_path):
    value = load(pool(tmp_path, observed=50), consumer(slot_supply={'runnable_chunks':0}), 110)
    assert value['ready','library']['reason']=='stale'
    assert value['ready','mac-cpu']['items']=={'runnable_chunks':0}
    assert value['compute','mac-cpu']['items']['active_processes']==10
    assert value['ready','mac-cpu']['state']=='other'
    bad=load({},consumer(slot_supply={'runnable_chunks':True}),110)
    assert bad['ready','mac-cpu']['reason']=='invalid'


def test_ready_own_clock_and_uncertain_preparation_counts(tmp_path):
    value=load(pool(tmp_path,unknown_owned_preparations=1),consumer(slot_supply={'runnable_chunks':9,'observed':50}),110)
    assert value['ready','mac-cpu']['reason']=='stale'
    assert value['ready','mac-cpu']['items']=={}
    assert value['preparation','library']['reason']=='fresh'
    assert 'active_processes' not in value['preparation','library']['items']


def test_whole_ready_requires_its_own_clock_not_the_poll_heartbeat(tmp_path):
    config=pool(tmp_path)
    path=Path(config['flow_preparation_progress']);data=json.loads(path.read_text())
    del data['ready_observed'];path.write_text(json.dumps(data))
    value=load(config,consumer(slot_supply={'runnable_chunks':3}),110)
    assert value['ready','library']=={'reason':'not_provided'}
    assert value['ready','mac-cpu']['items']=={'runnable_chunks':3}
    assert value['preparation','library']['reason']=='fresh'
    data['ready_observed']=50;path.write_text(json.dumps(data))
    value=load(config,consumer(),110)
    assert value['ready','library']['reason']=='stale' and value['ready','library']['observed']==50
    assert value['preparation','library']['reason']=='fresh'


def flow_sample(**changes):
    value={'schema':'native-preparation-transfer-flow-v1','scope':'household_video_source_ledger',
           'observed':110,'window_start':100,'window_end':110,'window_seconds':10,
           'requested_window_seconds':300,'coverage_start':100,
           'coverage':'partial_since_native_observation_start','state':'partial','reasons':[],
           'actual_received_bytes':1000,'retained_verified_range_bytes':800,
           'settlement_rate_bytes_per_second':100,'conservative_charge_bytes':999999}
    value.update(changes);return value


def test_transport_is_shared_and_uses_own_window_clock(tmp_path):
    config=pool(tmp_path,observed=130,transfer_flow=flow_sample())
    result=load(config,None,135)
    shared=result['transport','household-ledger']
    assert shared['rates']=={'bytes':100}
    assert shared['items']['actual_received_bytes']==1000
    assert 'rates' not in result['preparation','library']
    assert 'rates' not in result['ready','library']
    assert load(config,None,141)['transport','household-ledger']['reason']=='stale'


@pytest.mark.parametrize('change',[
    {'observed':109},{'window_end':111},{'window_start':99},
    {'coverage_start':101},{'coverage':'invented'},{'coverage':'complete'},
    {'settlement_rate_bytes_per_second':99999},{'actual_received_bytes':True},
    {'scope':'mac-cpu'},{'state':'unknown'},{'reasons':['conflicting_receipt']},
])
def test_invalid_transport_does_not_hide_native_occupancy(tmp_path,change):
    result=load(pool(tmp_path,transfer_flow=flow_sample(**change)),consumer(),110)
    assert result['transport','household-ledger']['reason']=='invalid'
    assert result['compute','mac-cpu']['items']['active_processes']==10


def test_controller_snapshot_does_not_revive_leaf_or_prove_child_alive(tmp_path):
    from .test_source_policy_metrics import installed
    plist,cfg=installed(tmp_path,'r2')
    runtime=Path(json.loads(cfg.read_text())['runtime'])
    state=runtime/'stage-feeder/supervisor/state.json';state.parent.mkdir(parents=True)
    state.write_text(json.dumps({'observed':110,'phase':'feeding','active':{'pid':123}}))
    config=pool(tmp_path,observed=10);config['source_policy_launch_agent']=str(plist)
    result=load(config,None,110)
    assert result['source_supervisor','library']['state']=='supervisor_feeding'
    assert result['source_supervisor','library']['items']=={}
    assert result['preparation','library']['reason']=='stale'
    state.write_text(json.dumps({'observed':110,'phase':'new_unmapped_phase'}))
    assert load(config,None,110)['source_supervisor','library']['state']=='supervisor_unmapped'
    assert load(config,None,141)['source_supervisor','library']['reason']=='stale'


def owned_flow(**changes):
    value=consumer(flow_scope='coordinator_owned_jobs',runnable_chunks=0,runnable_observed=100,runnable_state='known',
                   publication_pending_outputs=2,publication_pending_observed=110,publication_pending_state='known',
                   publication_queue={'queued':1,'publishing':1,'retry_wait':0,'held_recovery':0})
    value.update(changes);return value


def test_owned_runnable_and_publication_keep_independent_clocks(tmp_path):
    v=load({},owned_flow(),131)
    assert v['ready','mac-cpu']['reason']=='stale'
    assert v['publication_queue','mac-cpu']['items']['pending_outputs']==2
    assert v['publication_queue','mac-cpu']['observed']==110
    assert v['publication','mac-cpu']['reason']=='stale'


def test_invalid_new_flow_cannot_borrow_legacy_or_publisher_clock():
    v=load({},owned_flow(runnable_state='unknown',runnable_observed=None,
                         slot_supply={'runnable_chunks':99,'observed':110},publication_observed=110),110)
    assert v['ready','mac-cpu']=={'reason':'invalid'}
    assert v['publication','mac-cpu']['reason']=='fresh'
    assert v['publication_queue','mac-cpu']['items']['pending_outputs']==2
    v=load({},owned_flow(publication_queue={'queued':8,'publishing':1,'retry_wait':0,'held_recovery':0}),110)
    assert v['publication_queue','mac-cpu']=={'reason':'invalid'}


def test_native_owned_idle_zero_requires_known_scope_and_clock():
    v=load({},owned_flow(publication_pending_outputs=0,publication_queue=dict.fromkeys(('queued','publishing','retry_wait','held_recovery'),0)),110)
    assert v['ready','mac-cpu']['items']['runnable_chunks']==0
    assert v['publication_queue','mac-cpu']['items']['pending_outputs']==0
    assert load({},owned_flow(flow_scope='whole_library'),110)['ready','mac-cpu']=={'reason':'invalid'}


def test_producer_update_during_collection_uses_actual_completion_clock(tmp_path,monkeypatch):
    from . import flow_metrics
    config=pool(tmp_path,observed=149)
    original=flow_metrics.json.loads;events=[]
    def decoded(raw):
        value=original(raw)
        if isinstance(value,dict) and value.get('role')=='source-preparation':events.append('producer-read')
        return value
    def captured():
        assert 'producer-read' in events
        return 150
    monkeypatch.setattr(flow_metrics.json,'loads',decoded)
    value=load(config,None,148,capture_clock=captured)
    assert value['preparation','library']['reason']=='fresh'
    assert value['preparation','library']['observed']==149
    assert value['preparation','library']['captured']==150
    value=load(pool(tmp_path,observed=151),None,148,capture_clock=captured)
    assert value['preparation','library']['reason']=='stale'  # Genuine future is rejected.
