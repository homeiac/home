"""Only qualify the Mac rollout when it helps the whole production queue."""
import pytest

from compare_mac_face_parallelism import compare


def sample(when: int, saves: int, mac: int, scope: int = 1000) -> dict:
    return {'observed_timestamp_seconds':when,'saved_frames':saves,
            'bridges':{'mac':mac},'scope_frames':scope,
            'client_slots':12,'held_frames':0}


def test_local_speedup_without_total_speedup_does_not_qualify():
    result = compare(sample(0,0,0),sample(250,250,50),
                     sample(300,300,60),sample(550,540,180))
    assert result['mac_saved_per_minute']['trial'] > result['mac_saved_per_minute']['control']
    assert result['qualifies_for_dashboard_update'] is False


def test_changing_scope_is_not_valid_speed_evidence():
    with pytest.raises(ValueError,match='face_scope_or_global_slot_limit_changed'):
        compare(sample(0,0,0),sample(250,250,50),
                sample(300,300,60),sample(550,670,180,scope=1100))
