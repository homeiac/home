"""Bind video producer observations to execution_contract without actuating.

This CLI consumes JSON snapshots only: it does not open SQLite, inspect media,
query processes, or start a producer. The caller must obtain a consistent queue
snapshot and control/floor evidence from the real observers. Output is private.

Example (all paths absolute)::

  python3 scripts/perf/video_execution_adapter.py --contract contract.json \
    --member-id video --control control.json --coordinator RUN/progress.json \
    --progress RUN/ATTEMPT/progress.json --report-config report-config.json \
    --queue-snapshot queue-counts.json --output-dir NEW_RECEIPT_DIR --at-ns NS

Control schema: member_id, run_id, generation_root, artifact_sha256 (pins from
actual execution, not copied from contract), policy, plus optional floors
{observed_ns, protected_floors}, backlog {observed_ns, ready_backlog}, adjustment,
continuation, stop_reason. Queue snapshot: observed_ns, states, total (counts from
one SQL snapshot, including running claims). Optional --cleanup is the actual
execute() cleanup.json (observed/all_reaped/remaining_pids/group/pid).
Control is an explicit observer integration seam, not authority granted by this
adapter. Its origin and correctness still require owner/independent validation.
All JSON input bytes and generated receipt bytes are digest-bound in the result.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from execution_contract import check_execution


def ns(value: Any) -> int:
    """Convert an observed epoch in seconds without binary rounding of ns."""
    if isinstance(value, bool):
        raise ValueError('adapter:invalid_observation_time')
    try:
        number = Decimal(str(value)) * 1_000_000_000
        if not number.is_finite() or number <= 0:
            raise ValueError('adapter:invalid_observation_time')
        return int(number)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError('adapter:invalid_observation_time') from exc


def reference(path: Path, data: bytes) -> dict:
    """Identify the exact bytes interpreted, without printing their payload."""
    return {'path': str(path.resolve()), 'sha256': hashlib.sha256(data).hexdigest()}


def read_json(path: Path) -> tuple[dict, dict]:
    """Read one bounded explicit JSON input; never discover other files."""
    if not path.is_absolute():
        raise ValueError('adapter:absolute_input_required')
    with path.open('rb') as stream:
        data = stream.read(16 * 1024 * 1024 + 1)
    if len(data) > 16 * 1024 * 1024:
        raise ValueError('adapter:input_too_large')
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError('adapter:object_required')
    return value, reference(path, data)


def assemble(member: dict, inputs: dict, paths: dict, at_ns: int) -> tuple[dict, list[str]]:
    """Map actual coordinator/supervisor fields, preserving independent clocks."""
    control, coordinator, progress = (inputs[k] for k in ('control', 'coordinator', 'progress'))
    queue, config = inputs['queue_snapshot'], inputs['report_config']
    missing: list[str] = []
    if (control.get('member_id'), control.get('run_id')) != (member['id'], member['run_id']):
        raise ValueError('adapter:wrong_control_generation')
    root = Path(control['generation_root'])
    if not root.is_absolute() or paths['coordinator'].resolve() != (root / 'progress.json').resolve():
        raise ValueError('adapter:wrong_coordinator_generation')
    current = Path(config.get('household_progress', ''))
    if not current.is_absolute() or current.resolve() != paths['progress'].resolve():
        raise ValueError('adapter:not_current_progress_binding')
    attempts = [b.get('attempt') for b in coordinator.get('batches', [])]
    # The native producer binds each supervisor to a generation-local attempt.
    # A completed old attempt cannot replace the latest attempt of this generation.
    if not attempts or not isinstance(attempts[-1], str):
        raise ValueError('adapter:missing_active_attempt')
    attempt = attempts[-1]
    if Path(attempt).name != attempt or attempt in {'.', '..'}:
        raise ValueError('adapter:invalid_attempt')
    if paths['progress'].resolve() != (root / attempt / 'progress.json').resolve():
        raise ValueError('adapter:wrong_active_attempt')
    observed = ns(progress['observed'])
    age = member['max_observation_age_ns']
    if not 0 <= at_ns - observed <= age:
        raise ValueError('adapter:stale_or_future_progress')
    pins = control.get('artifact_sha256')
    if pins is None:
        missing.append('actual_execution_artifact_pins')
    policy = control.get('policy')
    if policy is None:
        missing.append('executed_policy_observation')
    # SQL queue scope does not depend on process availability.
    queue_ns = queue.get('observed_ns')
    if queue_ns is None:
        missing.append('queue_observation_clock')
    workers = progress.get('workers')
    launched = None
    active = None
    process_ns = None
    if isinstance(workers, list) and workers:
        pids = [w.get('pid') for w in workers]
        if (any(type(p) is not int or p <= 0 for p in pids)
                or len(pids) != len(set(pids))
                or any(type(w.get('alive')) is not bool for w in workers)):
            raise ValueError('adapter:invalid_process_observation')
        launched, active = len(workers), sum(w['alive'] for w in workers)
        process_ns = observed
        if 'active' in progress and progress['active'] != active:
            raise ValueError('adapter:process_count_mismatch')
    elif workers == [] and progress.get('phase') == 'staging':
        launched = 0  # Native staging explicitly has no worker dispatch yet.
    else:
        missing.append('worker_launch_observation')
    state = 'staging' if progress.get('phase') == 'staging' else 'running'
    cleanup = inputs.get('cleanup')
    if cleanup is not None:
        if paths['cleanup'].resolve() != (root / attempt / 'cleanup.json').resolve():
            raise ValueError('adapter:wrong_cleanup_attempt')
        if (cleanup.get('all_reaped') is not True or cleanup.get('remaining_pids') != []
                or type(cleanup.get('group')) is not int or cleanup['group'] <= 0
                or cleanup.get('pid') != cleanup['group']):
            raise ValueError('adapter:unverified_cleanup')
        process_ns = ns(cleanup['observed'])
        if process_ns < observed:
            # Supervisor can write after cleanup? That would invalidate closure.
            raise ValueError('adapter:cleanup_precedes_progress')
        active, state = 0, 'closed'
    elif progress.get('all_reaped'):
        missing.append('owned_group_cleanup_receipt')
        active = None
    elif active == 0 and launched:
        # Finished parent processes alone do not prove descendant cleanup.
        missing.append('owned_group_cleanup_receipt')
        active = None
    floors = control.get('floors')
    if floors is None:
        missing.append('configured_floor_observation')
    backlog = control.get('backlog')
    if backlog is None:
        missing.append('eligible_ready_backlog_observation')
    elif (type(backlog.get('observed_ns')) is not int
          or not 0 <= at_ns - backlog['observed_ns'] <= age):
        raise ValueError('adapter:stale_or_future_backlog')
    dispatched = ns(progress['started']) if launched and 'started' in progress else None
    if launched and dispatched is None:
        missing.append('actual_dispatch_time')
    receipt = {
        'member_id': member['id'], 'run_id': member['run_id'], 'observed_ns': observed,
        'artifact_sha256': pins, 'policy': policy, 'state': state,
        'launched_workers': launched, 'active_workers': active,
        'process_observed_ns': process_ns, 'dispatched_ns': dispatched,
        'queue_observed_ns': queue_ns,
        'queue': {'total': queue.get('total'), 'states': queue.get('states')},
        'floors_observed_ns': floors.get('observed_ns') if floors else None,
        'protected_floors': floors.get('protected_floors') if floors else None,
        'ready_backlog': backlog.get('ready_backlog') if backlog else None,
        'attempt': attempt,
    }
    for name in ('adjustment', 'continuation', 'stop_reason'):
        if name in control:
            receipt[name] = control[name]
    # Do not infer a typed stop reason from arbitrary exception prose.
    if coordinator.get('stop') and 'stop_reason' not in control:
        missing.append('typed_stop_reason')
    return receipt, missing


def write_json(path: Path, value: dict) -> dict:
    """Create a private new artifact without replacing any previous receipt."""
    data = (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    return reference(path, data)


def run(args: argparse.Namespace) -> dict:
    """Materialize receipt + observations and invoke the deterministic checker."""
    inputs, bindings, paths = {}, {}, {}
    for name in ('contract', 'control', 'coordinator', 'progress', 'report_config', 'queue_snapshot', 'cleanup'):
        path = getattr(args, name, None)
        if path is not None:
            inputs[name], bindings[name] = read_json(path)
            paths[name] = path
    contract = inputs['contract']
    members = [m for m in contract['members'] if m['id'] == args.member_id]
    if len(members) != 1 or len(contract['members']) != 1:
        raise ValueError('adapter:single_member_contract_required')
    receipt, missing = assemble(members[0], inputs, paths, args.at_ns)
    receipt['input_artifacts'] = bindings
    output = args.output_dir
    if not output.is_absolute():
        raise ValueError('adapter:absolute_output_required')
    output.mkdir(mode=0o700, parents=False, exist_ok=False)
    ref = write_json(output / 'receipt.json', receipt)
    observations = {'members': [{'id': args.member_id, **ref}]}
    obs_ref = write_json(output / 'observations.json', observations)
    result = {'check': 'video_execution_adapter', 'status': 'unknown', 'at_ns': args.at_ns,
              'missing_dependencies': missing, 'inputs': bindings,
              'receipt': ref, 'observations': obs_ref,
              'scope': 'bound_receipt_consistency_not_execution_authorization'}
    if not missing:
        try:
            result['execution_check'] = check_execution(contract, observations, args.at_ns, args.require_running)
            result['status'] = 'pass'
        except (ValueError, KeyError, TypeError, OSError) as exc:
            result['status'] = 'fail'
            result['failure'] = str(exc) if isinstance(exc, ValueError) else 'execution:malformed_or_missing_evidence'
    write_json(output / 'result.json', result)
    return result


def main() -> int:
    """Print a sanitized status; private paths remain in the output archive."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('contract', 'control', 'coordinator', 'progress', 'report-config', 'queue-snapshot', 'output-dir'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--cleanup', type=Path)
    parser.add_argument('--member-id', required=True)
    parser.add_argument('--at-ns', required=True, type=int)
    parser.add_argument('--require-running', action='store_true')
    try:
        result = run(parser.parse_args())
        print(json.dumps({k: result[k] for k in ('check', 'status', 'missing_dependencies')}
                         | {'failure': result.get('failure')}))
        return 0 if result['status'] == 'pass' else 2
    except (ValueError, KeyError, TypeError, OSError) as exc:
        code = str(exc) if isinstance(exc, ValueError) and str(exc).startswith('adapter:') else 'adapter:invalid_or_missing_input'
        print(json.dumps({'check': 'video_execution_adapter', 'status': 'fail', 'failure': code}))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
