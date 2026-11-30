"""Fabricated receipt fixtures only; no live queue, processes, media or services."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from video_execution_adapter import assemble, main, ns, run


@pytest.fixture
def fixture(tmp_path):
    root = tmp_path / 'generation'
    batch = root / 'attempt'
    batch.mkdir(parents=True)
    clock = 20_000_000_000
    artifacts = []
    for kind in ('runtime', 'launcher', 'session'):
        p = tmp_path / kind
        p.write_text(kind)
        artifacts.append({'kind': kind, 'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
    member = {'id': 'video', 'run_id': 'generation', 'owner': 'producer', 'resource_owner': 'resources',
              'requested_workers': 2, 'max_observation_age_ns': 5_000_000_000,
              'window': {'start_ns': 1_000_000_000, 'renewal_review_ns': 25_000_000_000,
                         'latest_dispatch_ns': 30_000_000_000, 'hard_end_ns': 40_000_000_000},
              'artifacts': artifacts, 'protected_floors': [{'id': 'rtx', 'workers': 3, 'duty_percent': 100}]}
    inputs = {'contract': {'version': 1, 'members': [member]},
              'coordinator': {'batches': [{'attempt': 'attempt'}]},
              'progress': {'observed': 20, 'started': 10, 'workers': [
                  {'pid': 100, 'alive': True}, {'pid': 101, 'alive': True}], 'active': 2},
              'queue_snapshot': {'observed_ns': clock, 'total': 4, 'states': {'running': 2, 'pending': 2}},
              'report_config': {'household_progress': str(batch / 'progress.json')},
              'control': {'member_id': 'video', 'run_id': 'generation', 'generation_root': str(root),
                          'artifact_sha256': {a['kind']: a['sha256'] for a in artifacts},
                          'policy': {'memory_pressure': 'warning', 'swap': 'warning'},
                          'floors': {'observed_ns': clock, 'protected_floors': member['protected_floors']},
                          'backlog': {'observed_ns': clock, 'ready_backlog': 2}}}
    paths = {k: tmp_path / (k + '.json') for k in inputs}
    paths.update(coordinator=root / 'progress.json', progress=batch / 'progress.json')
    def execute(require_running=True):
        for name, data in inputs.items():
            paths[name].write_text(json.dumps(data))
        args = argparse.Namespace(**paths, cleanup=paths.get('cleanup'), member_id='video',
                                  at_ns=clock, output_dir=tmp_path / 'output', require_running=require_running) if 'cleanup' not in paths else argparse.Namespace(**paths, member_id='video', at_ns=clock, output_dir=tmp_path / 'output', require_running=require_running)
        return run(args)
    return inputs, paths, member, execute, clock


def test_running_roundtrip(fixture):
    inputs, paths, _, execute, _ = fixture
    result = execute()
    assert result['status'] == 'pass'
    receipt = json.loads(Path(result['receipt']['path']).read_text())
    assert receipt['queue']['states']['running'] == 2
    assert receipt['active_workers'] == 2
    assert receipt['input_artifacts']['progress']['sha256'] == hashlib.sha256(paths['progress'].read_bytes()).hexdigest()
    assert Path(result['receipt']['path']).stat().st_mode & 0o777 == 0o600


def test_missing_process_does_not_remove_sql_running(fixture):
    inputs, paths, member, _, clock = fixture
    inputs['progress'].pop('workers')
    receipt, missing = assemble(member, inputs, paths, clock)
    assert receipt['active_workers'] is None
    assert receipt['queue']['states']['running'] == 2
    assert 'worker_launch_observation' in missing


@pytest.mark.parametrize('field,dependency', [('floors', 'configured_floor_observation'),
    ('policy', 'executed_policy_observation'), ('artifact_sha256', 'actual_execution_artifact_pins'),
    ('backlog', 'eligible_ready_backlog_observation')])
def test_missing_authority_is_unknown(fixture, field, dependency):
    inputs, _, _, execute, _ = fixture
    inputs['control'].pop(field)
    result = execute()
    assert result['status'] == 'unknown'
    assert dependency in result['missing_dependencies']


@pytest.mark.parametrize('mutation,code', [
    ('binding', 'not_current_progress_binding'), ('generation', 'wrong_control_generation'),
    ('attempt', 'wrong_active_attempt'), ('stale', 'stale_or_future_progress'),
    ('duplicate_pid', 'invalid_process_observation')])
def test_generation_process_binding(fixture, mutation, code):
    inputs, _, _, execute, _ = fixture
    if mutation == 'binding': inputs['report_config']['household_progress'] = '/another/progress.json'
    if mutation == 'generation': inputs['control']['run_id'] = 'old'
    if mutation == 'attempt': inputs['coordinator']['batches'].append({'attempt': 'new'})
    if mutation == 'stale': inputs['progress']['observed'] = 1
    if mutation == 'duplicate_pid': inputs['progress']['workers'][1]['pid'] = 100
    with pytest.raises(ValueError, match=code): execute()


def test_queue_scope_fails(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['queue_snapshot']['total'] = 5
    result = execute()
    assert result['status'] == 'fail'
    assert result['failure'] == 'execution:queue_scope_mismatch'


def test_floor_three_configured_zero_busy_cannot_reduce(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['control']['floors']['protected_floors'] = [{'id': 'rtx', 'workers': 0, 'duty_percent': 100}]
    assert execute()['failure'] == 'execution:protected_floor_reduced_or_unknown'


def test_no_renewal_invented(fixture):
    _, _, member, execute, _ = fixture
    member['window']['renewal_review_ns'] = 19_000_000_000
    assert execute()['failure'] == 'execution:renewal_decision_overdue'


def test_no_policy_inferred_from_memory_warning(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['progress']['warnings'] = [{'pressure': 2}]
    assert execute()['status'] == 'pass'


def test_pressure_stop_fails(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['control']['stop_reason'] = 'memory_pressure'
    assert execute()['failure'] == 'execution:pressure_only_stop'


def test_closed_needs_group_cleanup(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['progress']['all_reaped'] = True
    assert execute(False)['missing_dependencies'] == ['owned_group_cleanup_receipt']


def test_cleanup_bound_to_attempt(fixture):
    inputs, paths, _, execute, _ = fixture
    inputs['cleanup'] = {'observed': 20, 'all_reaped': True, 'remaining_pids': [], 'pid': 90, 'group': 90}
    paths['cleanup'] = paths['progress'].parent / 'cleanup.json'
    result = execute(False)
    assert result['status'] == 'pass'
    receipt = json.loads(Path(result['receipt']['path']).read_text())
    assert receipt['active_workers'] == 0 and receipt['state'] == 'closed'


def test_closed_cannot_pass_require_running(fixture):
    inputs, paths, _, execute, _ = fixture
    inputs['cleanup'] = {'observed': 20, 'all_reaped': True, 'remaining_pids': [], 'pid': 90, 'group': 90}
    paths['cleanup'] = paths['progress'].parent / 'cleanup.json'
    assert execute(True)['failure'] == 'execution:not_actually_running'


def test_reduced_launch_requires_decision(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['progress']['workers'].pop()
    inputs['progress']['active'] = 1
    assert execute()['failure'] == 'execution:silent_concurrency_reduction'


def test_artifact_drift_fails(fixture):
    _, _, member, execute, _ = fixture
    Path(member['artifacts'][0]['path']).write_text('changed')
    assert execute()['failure'] == 'execution:artifact_digest_mismatch'


def test_stale_floor_not_freshened(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['control']['floors']['observed_ns'] = 1
    assert execute()['failure'] == 'execution:stale_or_future_floors_observed_ns'


def test_stale_backlog(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['control']['backlog']['observed_ns'] = 1
    with pytest.raises(ValueError, match='stale_or_future_backlog'): execute()


def test_single_member_only_never_partial_swarm_pass(fixture):
    inputs, _, _, execute, _ = fixture
    inputs['contract']['members'].append(dict(inputs['contract']['members'][0], id='other'))
    with pytest.raises(ValueError, match='single_member_contract_required'): execute()


@pytest.mark.parametrize('value', [True, 'NaN', 'Infinity', 0])
def test_invalid_epoch(value):
    with pytest.raises(ValueError): ns(value)


def test_invalid_time_text():
    with pytest.raises(ValueError, match='invalid_observation_time'): ns('not-a-time')


@pytest.mark.parametrize('case', ['relative', 'array', 'oversize'])
def test_bounded_json_reads(tmp_path, case):
    from video_execution_adapter import read_json
    path = tmp_path / 'input.json'
    if case == 'relative':
        path = Path('relative.json')
    else:
        path.write_text('[]' if case == 'array' else ' ' * (16 * 1024 * 1024 + 1))
    with pytest.raises(ValueError): read_json(path)


@pytest.mark.parametrize('case,code', [
    ('root', 'wrong_coordinator_generation'), ('empty', 'missing_active_attempt'),
    ('traversal', 'invalid_attempt'), ('active_count', 'process_count_mismatch'),
    ('cleanup_path', 'wrong_cleanup_attempt'), ('cleanup_unproved', 'unverified_cleanup'),
    ('cleanup_old', 'cleanup_precedes_progress'), ('backlog_future', 'stale_or_future_backlog')])
def test_other_binding_failures(fixture, case, code):
    inputs, paths, member, _, clock = fixture
    if case == 'root': inputs['control']['generation_root'] = 'relative'
    if case == 'empty': inputs['coordinator']['batches'] = []
    if case == 'traversal': inputs['coordinator']['batches'][0]['attempt'] = '../attempt'
    if case == 'active_count': inputs['progress']['active'] = 99
    if case.startswith('cleanup'):
        inputs['cleanup'] = {'observed': 20, 'all_reaped': True, 'remaining_pids': [], 'pid': 90, 'group': 90}
        paths['cleanup'] = paths['progress'].parent / 'cleanup.json'
        if case == 'cleanup_path': paths['cleanup'] = paths['progress'].parent / 'wrong.json'
        if case == 'cleanup_unproved': inputs['cleanup']['remaining_pids'] = [90]
        if case == 'cleanup_old': inputs['cleanup']['observed'] = 19
    if case == 'backlog_future': inputs['control']['backlog']['observed_ns'] = clock + 1
    with pytest.raises(ValueError, match=code): assemble(member, inputs, paths, clock)


def test_staging_unknown_occupancy(fixture):
    inputs, paths, member, _, clock = fixture
    inputs['progress'] = {'observed': 20, 'phase': 'staging', 'workers': []}
    receipt, missing = assemble(member, inputs, paths, clock)
    assert receipt['launched_workers'] == 0
    assert receipt['active_workers'] is None
    assert receipt['state'] == 'staging' and not missing


def test_zero_parent_workers_does_not_prove_descendant_cleanup(fixture):
    inputs, paths, member, _, clock = fixture
    for worker in inputs['progress']['workers']: worker['alive'] = False
    inputs['progress']['active'] = 0
    receipt, missing = assemble(member, inputs, paths, clock)
    assert receipt['active_workers'] is None
    assert 'owned_group_cleanup_receipt' in missing


def test_missing_clocks_stop_and_dispatch(fixture):
    inputs, paths, member, _, clock = fixture
    inputs['queue_snapshot'].pop('observed_ns')
    inputs['progress'].pop('started')
    inputs['coordinator']['stop'] = 'exception'
    _, missing = assemble(member, inputs, paths, clock)
    assert set(missing) == {'queue_observation_clock', 'actual_dispatch_time', 'typed_stop_reason'}


def test_relative_output_rejected(fixture):
    inputs, paths, _, _, clock = fixture
    for name, data in inputs.items(): paths[name].write_text(json.dumps(data))
    args = argparse.Namespace(**paths, cleanup=None, member_id='video', at_ns=clock,
                              output_dir=Path('relative'), require_running=False)
    with pytest.raises(ValueError, match='absolute_output_required'): run(args)


def test_valid_continuation_and_adjustment(fixture):
    inputs, paths, member, execute, clock = fixture
    member['window']['renewal_review_ns'] = 19_000_000_000
    inputs['progress']['workers'].pop()
    inputs['progress']['active'] = 1
    for field, action, basis in [('continuation', 'hold', 'source_io_guard'),
                                  ('adjustment', 'input_unavailable', 'input_unavailable')]:
        path = paths['control'].parent / (field + '-decision.json')
        value = {'member_id': 'video', 'run_id': 'generation', 'owner': 'resources',
                 'observed_ns': clock, 'action': action, 'basis': basis}
        path.write_text(json.dumps(value))
        evidence = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        inputs['control'][field] = ({'action': action, 'owner': 'resources', 'evidence': evidence}
                                   if field == 'continuation' else {'reason': action, 'evidence': evidence})
    assert execute()['status'] == 'pass'


@pytest.mark.parametrize('result,status', [({'status': 'pass'}, 0), ({'status': 'unknown'}, 2)])
def test_cli_status(monkeypatch, capsys, result, status):
    import video_execution_adapter as adapter
    argv = ['adapter']
    for flag in ('contract', 'control', 'coordinator', 'progress', 'report-config', 'queue-snapshot', 'output-dir'):
        argv += ['--' + flag, '/fabricated/' + flag]
    argv += ['--member-id', 'video', '--at-ns', '20']
    monkeypatch.setattr(sys, 'argv', argv)
    monkeypatch.setattr(adapter, 'run', lambda args: result | {'check': 'video_execution_adapter', 'missing_dependencies': []})
    assert adapter.main() == status
    assert json.loads(capsys.readouterr().out)['status'] == result['status']


@pytest.mark.parametrize('error,code', [(ValueError('adapter:binding'), 'adapter:binding'),
                                       (OSError('private path'), 'adapter:invalid_or_missing_input')])
def test_cli_sanitizes_errors(monkeypatch, capsys, error, code):
    import video_execution_adapter as adapter
    argv = ['adapter']
    for flag in ('contract', 'control', 'coordinator', 'progress', 'report-config', 'queue-snapshot', 'output-dir'):
        argv += ['--' + flag, '/fabricated/' + flag]
    argv += ['--member-id', 'video', '--at-ns', '20']
    monkeypatch.setattr(sys, 'argv', argv)
    def fail(args): raise error
    monkeypatch.setattr(adapter, 'run', fail)
    assert adapter.main() == 2
    assert json.loads(capsys.readouterr().out)['failure'] == code


def test_script_entrypoint_missing_inputs(monkeypatch, capsys):
    import runpy
    import video_execution_adapter as adapter
    argv = ['adapter']
    for flag in ('contract', 'control', 'coordinator', 'progress', 'report-config', 'queue-snapshot', 'output-dir'):
        argv += ['--' + flag, '/fabricated/' + flag]
    argv += ['--member-id', 'video', '--at-ns', '20']
    monkeypatch.setattr(sys, 'argv', argv)
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(adapter.__file__, run_name='__main__')
    assert exc.value.code == 2
    assert json.loads(capsys.readouterr().out)['status'] == 'fail'
