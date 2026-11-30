"""Synthetic SQL/provenance counterexamples; no native queue or execution calls."""

from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from .execution_metrics import MAX_PROVENANCE_BYTES, read_counts
from . import execution_metrics
from .report import render
from . import test_report as report_tests


def attribution(*args, **kwargs):
    value = read_counts(*args, **kwargs)
    return {key: value[key] for key in ('counts', 'reason')}


@pytest.fixture
def queue():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""CREATE TABLE jobs(asset,source_version,evidence_manifest,state,access_observed);
        CREATE TABLE temporal_stages(asset,source_version,stage,profile,reference,digest,attempt);
        CREATE TABLE temporal_execution(asset,source_version,stage,profile,output_reference,
        output_sha256,execution_backend,provenance_reference,provenance_sha256,accepted_at);""")
        yield db


def accepted(db, root: Path, asset="a", backend="mac-cpu"):
    proof = {"schema": "temporal-execution-origin-v1", "evidence": {"run": "pinned-fixture"}, "asset": asset, "source_version": "v1", "stage": "joints", "profile": "p1",
             "output_reference": f"/{asset}/manifest.json", "output_sha256": "a" * 64,
             "execution_backend": backend}
    path = root / f"{asset}.json"
    raw = json.dumps(proof).encode(); path.write_bytes(raw)
    db.execute("INSERT INTO jobs VALUES(?,?,?,'complete',100)", (asset, "v1", proof['output_reference']))
    db.execute("INSERT INTO temporal_stages VALUES(?,?,?,?,?,?,?)", (asset, "v1", "joints", "p1", proof['output_reference'], proof['output_sha256'], "attempt"))
    db.execute("INSERT INTO temporal_execution VALUES(?,?,?,?,?,?,?,?,?,?)", (asset, "v1", "joints", "p1", proof['output_reference'], proof['output_sha256'], backend, str(path), hashlib.sha256(raw).hexdigest(), 100))
    return path


def test_distinct_backend_counts_once_and_no_reuse_credit(queue, tmp_path):
    for asset, backend in (("a", "mac-cpu"), ("b", "still-fawn-vm108/cpu"), ("c", "chief-horse-host/cpu"), ("d", "fun-bedbug-ct112/cpu"), ("e", "pve-vm107/cpu")):
        accepted(queue, tmp_path, asset, backend)
    queue.execute("INSERT INTO jobs VALUES('reused','v1','reference','reused',100)")
    value = attribution(queue, 5)
    assert value == {"counts": {"mac-cpu": 1, "still-fawn-vm108/cpu": 1, "chief-horse-host/cpu": 1, "fun-bedbug-ct112/cpu": 1, "pve-vm107/cpu": 1}, "reason": "verified"}
    sample = report_tests.ReporterTests().sample(tmp_path); sample['household_new'] = 5; sample['execution_attribution'] = value
    text = render(sample)
    for backend in value['counts']:
        assert f'knowledge_index_video_completed_by_backend{{backend="{backend}",scope="household_library",stage="temporal_evidence"}} 1' in text


@pytest.mark.parametrize('change', [
    "DELETE FROM temporal_execution", "DELETE FROM temporal_stages",
    "UPDATE jobs SET source_version='changed'", "UPDATE jobs SET evidence_manifest='other'",
    "UPDATE temporal_stages SET digest='different'", "UPDATE temporal_execution SET profile='other'",
    "UPDATE temporal_execution SET execution_backend='still-fawn-vm108/cpu'",
    "UPDATE temporal_execution SET accepted_at=-1", "UPDATE temporal_execution SET accepted_at='nan'",
    "UPDATE temporal_execution SET provenance_sha256='wrong'", "UPDATE temporal_execution SET output_sha256='wrong'",
    "INSERT INTO temporal_execution SELECT * FROM temporal_execution",
])
def test_wrong_version_output_stage_executor_or_ambiguous_authority_is_unknown(queue, tmp_path, change):
    accepted(queue, tmp_path); queue.execute(change)
    assert attribution(queue, 1) == {"counts": {"unknown": 1}, "reason": "partial"}


@pytest.mark.parametrize('kind', ('missing', 'tamper', 'oversize', 'invalid_json', 'wrong_binding', 'wrong_type', 'unknown_backend', 'missing_evidence', 'bad_schema'))
def test_invalid_proof_never_becomes_mac_by_default(queue, tmp_path, kind):
    path = accepted(queue, tmp_path)
    if kind == 'missing':
        path.unlink()
    elif kind == 'tamper':
        path.write_text('changed')
    elif kind in ('missing_evidence', 'bad_schema'):
        proof = json.loads(path.read_text()); proof['evidence' if kind == 'missing_evidence' else 'schema'] = None
        raw = json.dumps(proof).encode(); path.write_bytes(raw)
        queue.execute('UPDATE temporal_execution SET provenance_sha256=?', (hashlib.sha256(raw).hexdigest(),))
    else:
        raw = (b'x' * (MAX_PROVENANCE_BYTES + 1) if kind == 'oversize' else
               b'{' if kind == 'invalid_json' else b'[]' if kind == 'wrong_type' else
               json.dumps({**json.loads(path.read_text()), 'execution_backend': 'unsupported' if kind == 'unknown_backend' else 'still-fawn-vm108/cpu'}).encode())
        path.write_bytes(raw)
        queue.execute('UPDATE temporal_execution SET provenance_sha256=?', (hashlib.sha256(raw).hexdigest(),))
        if kind == 'unknown_backend': queue.execute("UPDATE temporal_execution SET execution_backend='unsupported'")
    assert attribution(queue, 1)['counts'] == {'unknown': 1}


def test_missing_schema_and_count_mismatch_preserve_total(queue, tmp_path):
    assert attribution(queue, 0) == {'counts': {'unknown': 0}, 'reason': 'empty_scope'}
    accepted(queue, tmp_path)
    assert attribution(queue, 2) == {'counts': {'unknown': 2}, 'reason': 'scope_mismatch'}
    queue.execute('DROP TABLE temporal_execution')
    assert attribution(queue, 1) == {'counts': {'unknown': 1}, 'reason': 'authority_unavailable'}
    sample = report_tests.ReporterTests().sample(tmp_path); sample['household_new'] = 8
    text = render(sample)
    assert 'backend="unknown",scope="household_library",stage="temporal_evidence"} 8' in text
    assert 'backend="mac-cpu",scope="household_library",stage="temporal_evidence"} 8' not in text


def test_partial_bindings_do_not_hide_complete_jobs(queue, tmp_path):
    accepted(queue, tmp_path, 'a'); accepted(queue, tmp_path, 'b', 'still-fawn-vm108/cpu')
    queue.execute("DELETE FROM temporal_execution WHERE asset='a'")
    assert attribution(queue, 2) == {'counts': {'unknown': 1, 'still-fawn-vm108/cpu': 1}, 'reason': 'partial'}


def test_aggregate_provenance_read_budget_is_bounded(queue, tmp_path, monkeypatch):
    path = accepted(queue, tmp_path, 'a')
    accepted(queue, tmp_path, 'b', 'still-fawn-vm108/cpu')
    monkeypatch.setattr(execution_metrics, 'MAX_SNAPSHOT_BYTES', len(path.read_bytes()) + 1)
    value = attribution(queue, 2)
    assert value == {'counts': {'mac-cpu': 1, 'unknown': 1}, 'reason': 'partial'}


def test_warm_cache_reads_no_historical_proofs_and_invalidates_modified_file(queue, tmp_path):
    path = accepted(queue, tmp_path)
    cache = tmp_path / 'validation.json'
    cold = read_counts(queue, 1, cache, observed=150)
    warm = read_counts(queue, 1, cache, observed=151)
    assert cold['verification']['proof_reads'] == 1
    assert warm['verification']['proof_reads'] == 0
    assert warm['verification']['cache_hits'] == 1
    assert warm['recent'] == {'mac-cpu': 1} and warm['rate_available']
    path.write_text('tampered')
    changed = read_counts(queue, 1, cache, observed=152)
    assert changed['counts'] == {'unknown': 1} and changed['rate_available']
    assert changed['recent'] == {'unknown': 1}


def test_new_output_does_not_rehash_existing_proof(queue, tmp_path):
    accepted(queue, tmp_path, 'a'); cache = tmp_path / 'validation.json'
    read_counts(queue, 1, cache, observed=150)
    accepted(queue, tmp_path, 'b', 'still-fawn-vm108/cpu')
    value = read_counts(queue, 2, cache, observed=151)
    assert value['verification']['cache_hits'] == 1
    assert value['verification']['proof_reads'] == 1
    assert sum(value['counts'].values()) == 2


def test_backfill_cannot_invent_accepted_window_rate(queue, tmp_path):
    accepted(queue, tmp_path)
    # Historical origin verified now still records the original acceptance at100.
    old = read_counts(queue, 1, observed=1100)
    assert old['recent'] == {'mac-cpu': 0} and old['rate_available']
    # A relabeled acceptance time conflicts with the actual native job acceptance.
    queue.execute('UPDATE temporal_execution SET accepted_at=1090')
    assert read_counts(queue, 1, observed=1100)['counts'] == {'unknown': 1}
    queue.execute('DELETE FROM temporal_execution')
    assert read_counts(queue, 1, observed=1100)['rate_available']
    # Known native acceptance time preserves unknown-executor useful output.
    queue.execute('UPDATE jobs SET access_observed=1090')
    recent = read_counts(queue, 1, observed=1100)
    assert recent['rate_available'] and recent['recent'] == {'unknown': 1}


@pytest.mark.parametrize('cache_bytes', (b'{', b'[]', b'{"schema":"wrong"}'))
def test_bad_derived_cache_is_rebuilt(queue, tmp_path, cache_bytes):
    accepted(queue, tmp_path)
    cache = tmp_path / 'cache.json'; cache.write_bytes(cache_bytes)
    value = read_counts(queue, 1, cache, observed=150)
    assert value['counts'] == {'mac-cpu': 1}
    assert value['verification']['proof_reads'] == 1


def test_read_budget_order_is_stable_and_incremental(queue, tmp_path, monkeypatch):
    path = accepted(queue, tmp_path, 'b', 'still-fawn-vm108/cpu')
    a = accepted(queue, tmp_path, 'a')
    cache = tmp_path / 'cache.json'
    monkeypatch.setattr(execution_metrics, 'MAX_SNAPSHOT_BYTES', len(a.read_bytes()) + 1)
    cold = read_counts(queue, 2, cache, observed=150)
    assert cold['counts'] == {'mac-cpu': 1, 'unknown': 1}
    assert cold['rate_available'] and sum(cold['recent'].values()) == 2
    warm = read_counts(queue, 2, cache, observed=151)
    # Increase only to fit the next backend's slightly longer native ID.
    monkeypatch.setattr(execution_metrics, 'MAX_SNAPSHOT_BYTES', len(path.read_bytes()) + 1)
    complete = read_counts(queue, 2, cache, observed=152)
    assert complete['counts'] == {'mac-cpu': 1, 'still-fawn-vm108/cpu': 1}
    assert complete['rate_available']
    assert warm['verification']['cache_hits'] >= 1


def test_unwritable_optional_cache_and_symlink_proof_are_safe(queue, tmp_path):
    path = accepted(queue, tmp_path)
    result = read_counts(queue, 1, tmp_path / 'absent' / 'cache.json', observed=150)
    assert result['counts'] == {'mac-cpu': 1} and not result['cache_saved']
    target = tmp_path / 'moved.json'; path.rename(target); path.symlink_to(target)
    assert read_counts(queue, 1, observed=150)['counts'] == {'unknown': 1}


@pytest.mark.parametrize('stamp', (None, 0, -1, 'unknown', 2000))
def test_unknown_or_future_native_acceptance_time_blocks_rate(queue, tmp_path, stamp):
    accepted(queue, tmp_path)
    queue.execute('DELETE FROM temporal_execution')
    queue.execute('UPDATE jobs SET access_observed=?', (stamp,))
    value = read_counts(queue, 1, observed=1100)
    assert not value['rate_available'] and value['counts'] == {'unknown': 1}


def test_backend_migration_preserves_whole_workload_acceptance_rate(queue, tmp_path):
    accepted(queue, tmp_path)
    proof_row = queue.execute('SELECT * FROM temporal_execution').fetchone()
    queue.execute('DELETE FROM temporal_execution')
    before = read_counts(queue, 1, observed=150)
    queue.execute('INSERT INTO temporal_execution VALUES(?,?,?,?,?,?,?,?,?,?)', proof_row)
    after = read_counts(queue, 1, observed=151)
    assert before['recent'] == {'unknown': 1} and after['recent'] == {'mac-cpu': 1}
    assert sum(before['recent'].values()) == sum(after['recent'].values()) == 1
    assert before['rate_available'] and after['rate_available']


def test_physical_still_host_remains_distinct_from_vm108(queue,tmp_path):
    accepted(queue,tmp_path,'host','still-fawn-host/cpu')
    accepted(queue,tmp_path,'vm','still-fawn-vm108/cpu')
    result=read_counts(queue,2,observed=110)
    assert result['counts']=={'still-fawn-host/cpu':1,'still-fawn-vm108/cpu':1}
    assert result['recent']=={'still-fawn-host/cpu':1,'still-fawn-vm108/cpu':1}
