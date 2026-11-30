"""Read-only native snapshots for the visual flow; never manufacture process state."""

import json
import math
from pathlib import Path
from typing import Any, Callable

try:
    from .pipeline_metrics import observed_local_workers
except ImportError:
    from pipeline_metrics import observed_local_workers

PREFIX = 'knowledge_index_video_'
METRIC_NAMES = tuple(PREFIX + name for name in (
    'flow_items', 'flow_observed_timestamp_seconds', 'flow_state',
    'flow_observation_available', 'flow_rate_per_second',
))
NODES = ('mac-cpu', 'still-fawn-host/cpu', 'still-fawn-vm108/cpu', 'chief-horse-host/cpu',
         'fun-bedbug-ct112/cpu', 'pve-vm107/cpu')
STATES = frozenset(('starting', 'source_ready', 'access', 'preparing', 'reading',
                   'reading_extent', 'copying', 'checking', 'verifying', 'checkpoint',
                   'checkpointing', 'waiting', 'input_wait', 'admission_wait',
                   'peer_hold', 'paused', 'stopped', 'closed', 'draining', 'active',
                   'idle', 'publishing', 'publish', 'running', 'source_io_hold',
                   'failed', 'recovering', 'extracting', 'waiting_for_protected_peer_recovery', 'other'))


def _clock(value: Any, now: float) -> tuple[float, str]:
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError('observation_clock')
    return value, 'fresh' if 0 <= now - value <= 30 else 'stale'


def _number(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise ValueError('native_count')
    return value


def _observation(value: dict, now: float, clock: str, phase: str,
                 counts: dict[str, Any]) -> dict:
    stamp, reason = _clock(value[clock], now)
    state = value[phase]
    if not isinstance(state, str):
        raise ValueError('native_phase')
    measured = {kind: _number(count) for kind, count in counts.items()}
    return {'observed': stamp, 'reason': reason, 'state': state if state in STATES else 'other',
            'items': measured if reason == 'fresh' else {}}


def load(config: dict, consumer: dict | None, now: float) -> dict:
    """Only current configured snapshots; raw serial ready_sources is not runnable."""
    result = {('preparation', 'library'): {'reason': 'not_provided'},
              ('ready', 'library'): {'reason': 'not_provided'},
              ('ready', 'mac-cpu'): {'reason': 'not_provided'},
              ('publication', 'mac-cpu'): {'reason': 'not_provided'}}
    result.update({('compute', node): {'reason': 'not_provided'} for node in NODES})
    if config.get('_observation_overlay_invalid'):
        return {key: {'reason': 'invalid'} for key in result}
    path = config.get('flow_preparation_progress') or config.get('pipeline_feeder_progress')
    if path:
        try:
            with Path(path).open('rb') as stream:
                raw = stream.read((1 << 20) + 1)
            if len(raw) > (1 << 20):
                raise ValueError('snapshot_size')
            prep = json.loads(raw)
            if prep.get('role') != 'source-preparation':
                if config.get('flow_preparation_progress'):
                    raise ValueError('preparation_schema')
                # Existing owner-bound serial progress supports only its phase
                # and clock, never strict runnable readiness or process counts.
                result[('preparation', 'library')] = _observation(prep, now, 'observed', 'phase', {})
                prep = None
            for component, fields in (
                ('preparation', {'active_processes': 'active_workers'}),
                ('ready', {'runnable_sources': 'ready_claimable_sources',
                           'held_sources': 'held_ready_sources',
                           'claimed_sources': 'claimed_checkpoint_sources'}),
            ):
                try:
                    if prep is None:
                        continue
                    counts = {kind: prep[field] for kind, field in fields.items() if field in prep}
                    if component == 'preparation' and prep.get('unknown_owned_preparations', 0):
                        counts.pop('active_processes', None)
                    if not counts and component != 'preparation':
                        continue
                    if prep.get('all_reaped') and counts.get('active_processes', 0):
                        raise ValueError('reaped_preparation_conflict')
                    clock = 'ready_observed' if component == 'ready' else 'observed'
                    if clock not in prep:
                        continue
                    result[(component, 'library')] = _observation(prep, now, clock, 'phase', counts)
                except (ValueError, KeyError, TypeError):
                    result[(component, 'library')] = {'reason': 'invalid'}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            for component in ('preparation', 'ready'):
                result[(component, 'library')] = {'reason': 'invalid'}
    if consumer is not None and not isinstance(consumer, dict):
        result[('compute', 'mac-cpu')] = {'reason': 'invalid'}
        result[('publication', 'mac-cpu')] = {'reason': 'invalid'}
        consumer = None
    if consumer is not None:
        try:
            count = observed_local_workers(consumer)
            result[('compute', 'mac-cpu')] = _observation(
                consumer, now, 'observed', 'phase', {'active_processes': count})
        except (ValueError, KeyError, TypeError):
            result[('compute', 'mac-cpu')] = {'reason': 'invalid'}
        supply = consumer.get('slot_supply')
        if isinstance(supply, dict) and 'runnable_chunks' in supply:
            try:
                result[('ready', 'mac-cpu')] = _observation(
                    {'observed': supply.get('observed', consumer['observed']), 'phase': 'other'},
                    now, 'observed', 'phase', {'runnable_chunks': supply['runnable_chunks']})
            except (ValueError, KeyError, TypeError):
                result[('ready', 'mac-cpu')] = {'reason': 'invalid'}
        if 'publication_observed' in consumer:
            try:
                count = observed_local_workers({'workers': consumer['publication_workers'],
                                                'all_reaped': consumer.get('all_reaped', False)})
                result[('publication', 'mac-cpu')] = _observation(
                    consumer, now, 'publication_observed', 'publication_state',
                    {'active_processes': count})
            except (ValueError, KeyError, TypeError):
                result[('publication', 'mac-cpu')] = {'reason': 'invalid'}
    # Remote completions and configured slots do not establish current remote
    # processes. No remote observer or rate measurement is invented here.
    return result


def render(data: dict, gauge: Callable, base: dict[str, str]) -> None:
    """Availability flags are not counts; no negative display sentinel is exported."""
    for (component, node), value in sorted(data.items()):
        labels = {**base, 'component': component, 'node': node}
        gauge('flow_observation_available', 'Native flow snapshot availability, not worker activity.',
              [({**labels, 'reason': value['reason']}, int(value['reason'] == 'fresh'))])
        if 'observed' in value:
            gauge('flow_observed_timestamp_seconds', 'Original component observation clock; reporter refresh is separate.',
                  [(labels, value['observed'])])
        if value['reason'] == 'fresh':
            gauge('flow_items', 'Explicit native counts; runnable candidates exclude held/claimed and require dispatch revalidation.',
                  [({**labels, 'kind': kind}, count) for kind, count in value['items'].items()])
            gauge('flow_state', 'Native coordinator state, not a count of waiting workers or CPU advancement.',
                  [({**labels, 'state': value['state']}, 1)])
    gauge('flow_rate_per_second', 'Qualified measured source bytes or ready arrivals per second; absent when unobserved.', [])
