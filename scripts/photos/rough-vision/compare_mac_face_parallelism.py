"""Qualify an increase in Mac Daft slots using matched live save windows."""
import argparse
import json
from pathlib import Path

from compare_face_client_windows import snapshot


def rate(start: dict, end: dict, bridge: str | None = None) -> float:
    if bridge:
        count = end['bridges'].get(bridge,0) - start['bridges'].get(bridge,0)
    else:
        count = end['saved_frames'] - start['saved_frames']
    return count*60/(end['observed_timestamp_seconds']-start['observed_timestamp_seconds'])


def compare(base_start: dict, base_end: dict, trial_start: dict, trial_end: dict) -> dict:
    """Count unique saves across all clients and separately credit the Mac."""
    control_seconds = base_end['observed_timestamp_seconds']-base_start['observed_timestamp_seconds']
    trial_seconds = trial_end['observed_timestamp_seconds']-trial_start['observed_timestamp_seconds']
    samples = (base_start,base_end,trial_start,trial_end)
    if len({s['client_slots'] for s in samples}) != 1 or len({s['scope_frames'] for s in samples}) != 1:
        raise ValueError('face_scope_or_global_slot_limit_changed')
    if not 240 <= control_seconds or not 240 <= trial_seconds or not 0.85 <= trial_seconds/control_seconds <= 1.15:
        raise ValueError('need_comparable_active_windows_of_at_least_four_minutes')
    if base_end['observed_timestamp_seconds'] >= trial_start['observed_timestamp_seconds']:
        raise ValueError('overlapping_mac_trial_windows')
    control, trial = rate(base_start,base_end),rate(trial_start,trial_end)
    control_mac, trial_mac = rate(base_start,base_end,'mac'),rate(trial_start,trial_end,'mac')
    qualified = control>0 and control_mac>0 and trial>control and trial_mac>control_mac
    return {'control_seconds':control_seconds,'trial_seconds':trial_seconds,
            'all_saved_per_minute':{'control':control,'trial':trial},
            'mac_saved_per_minute':{'control':control_mac,'trial':trial_mac},
            'held_delta':{'control':int(base_end['held_frames']-base_start['held_frames']),
                          'trial':int(trial_end['held_frames']-trial_start['held_frames'])},
            'qualifies_for_dashboard_update':qualified}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshots',type=Path,nargs=4,metavar=('CONTROL_START','CONTROL_END','TRIAL_START','TRIAL_END'))
    args = parser.parse_args()
    result = compare(*(snapshot(path) for path in args.snapshots))
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
