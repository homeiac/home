import json
import sqlite3

from executive_enrichment_metrics import render


def test_saved_only_terminal_rows_participants_and_missing_gpu(tmp_path):
    with sqlite3.connect(tmp_path / "group-queue.sqlite3") as db:
        db.execute("CREATE TABLE jobs(status TEXT,outcome TEXT,updated REAL)")
        outcome = {
            "backend": "saved-evidence",
            "actions": 4,
            "faces": 2,
            "model_calls": 0,
            "unresolved_slots": 0,
        }
        db.executemany(
            "INSERT INTO jobs VALUES(?,?,50)",
            [
                (state, json.dumps({**outcome, **change}))
                for state, change in [
                    ("reused", {}),
                    ("complete", {}),
                    ("reused", {"backend": "rtx3070"}),
                    ("reused", {"unresolved_slots": 1}),
                    ("reused", {"model_calls": 2}),
                ]
            ],
        )
    (tmp_path / "participant-progress.json").write_text(
        json.dumps(
            {
                "photos_scanned": 7,
                "total_photos": 10,
                "failed_photos": 2,
                "linked_mentions": 2,
                "unresolved_mentions": 4,
                "updated": 45,
            }
        )
    )
    (tmp_path / "action-plan-summary.json").write_text(
        json.dumps(
            {
                "cutoff": 42,
                "pending": 2,
                "counts": {
                    "photos_scanned": 2,
                    "residual_photos": 1,
                    "residual_slots": 2,
                    "full_actor_batches_if_no_reuse": 6,
                    "residual_actor_batches": 4,
                },
            }
        )
    )
    result = render(tmp_path, {"cpu_percent": 0, "pressure": 1}, 100)
    assert (
        'knowledge_index_saved_action_photos{backend="saved-evidence",state="reused"} 1\n'
        in result
    )
    assert (
        'knowledge_index_saved_action_facts{backend="saved-evidence",state="reused"} 4\n'
        in result
    )
    assert 'knowledge_index_participant_photos{state="remaining"} 3\n' in result
    assert "knowledge_index_participant_updated_timestamp_seconds 45\n" in result
    assert 'knowledge_index_mac_host_probe_available{probe="gpu"} 0\n' in result
    assert "knowledge_index_mac_host_gpu_percent" not in result
    assert "knowledge_index_mac_host_cpu_percent 0\n" in result
    assert "knowledge_index_action_plan_cutoff_timestamp_seconds 42\n" in result
    assert 'knowledge_index_action_plan_actor_batches{scope="residual"} 4\n' in result
    gpu = render(tmp_path, {"gpu_percent": 0, "cpu_percent": 101}, 130)
    assert (
        "knowledge_index_mac_host_gpu_percent 0\n" in gpu
        and "knowledge_index_mac_host_cpu_percent" not in gpu
    )
