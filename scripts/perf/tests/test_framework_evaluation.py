"""Framework-first gate counterexamples; no searches, agents or production actions."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

PERF = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PERF))
from framework_evaluation import check_framework_evaluation, text


@pytest.fixture
def case(tmp_path):
    path = tmp_path / 'research.md'
    path.write_text('Synthetic archived docs, maintenance assessment and bounded probe result.')
    ref = {'path': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    existing = dict(id='current', kind='existing', coverage={'dispatch': 'gap'},
                    adoption_cost='No migration', maintenance='Owned code', evidence=ref,
                    rejection_reason='Does not distribute independent work')
    framework = dict(id='library', kind='framework', coverage={'dispatch': 'supported'},
                     official_sources=['https://example.org/official-docs'], evidence=ref,
                     adoption_cost='Reuse the worker adapter', maintenance='Release evidence archived')
    record = dict(version=1, work_item='item-1', scope='dispatch', evaluated_at_ns=100,
                  requirements=['dispatch'], searches=[{'query': 'distributed video processing framework',
                  'requirements': ['dispatch'], 'evidence': ref}], candidates=[existing, framework],
                  selected='library', selection_reason='Meets the actual contract', reuse=[],
                  custom_work=[], revisit_when='Source or execution contract changes')
    return record, tmp_path, ref


def check(case, **kwargs):
    record, base, _ = case
    return check_framework_evaluation(record, work_item='item-1', scope='dispatch', at_ns=200,
                                     base=base, **kwargs)


def custom(case):
    record, _, ref = case
    record['candidates'][1].update(coverage={'dispatch': 'gap'}, rejection_reason='Probe disproves fit')
    record['candidates'].append(dict(id='adapter', kind='custom', coverage={'dispatch': 'supported'},
        adoption_cost='One adapter only', maintenance='Existing owner', evidence=ref))
    record.update(selected='adapter', custom_work=[dict(requirement='dispatch', framework='library',
        reason='Only the missing adapter is custom', evidence=ref)])


def test_supported_framework_and_evidence_bound_custom_gap(case):
    assert check(case)['selected'] == 'library'
    custom(case)
    assert check(case, implementation_started_ns=150)['custom_requirements'] == ['dispatch']


def test_no_suitable_framework_requires_archived_negative_search(case):
    custom(case)
    record, _, ref = case
    record['candidates'].pop(1)
    record['custom_work'][0]['framework'] = None
    with pytest.raises(ValueError, match='evidence_missing'):
        check(case)
    record['no_framework_found'] = ref
    assert check(case)['selected'] == 'adapter'


@pytest.mark.parametrize('field,value,error', [
    ('version', 2, 'version'), ('version', True, 'version'),
    ('work_item', 'other', 'scope'), ('scope', 'other', 'scope'),
    ('evaluated_at_ns', 201, 'clock'), ('evaluated_at_ns', True, 'clock'),
    ('requirements', [], 'requirements_missing'), ('requirements', ['x', 'x'], 'requirements_missing'),
    ('requirements', [''], 'requirements_missing'), ('searches', [], 'search_missing'),
    ('candidates', [], 'candidates_missing'), ('selected', 'absent', 'selection_missing'),
    ('selection_reason', '', 'selection_missing'), ('revisit_when', '', 'selection_missing'),
    ('reuse', ['absent'], 'reuse_invalid'), ('custom_work', None, 'custom_scope_invalid'),
])
def test_incomplete_or_mismatched_evaluations_block(case, field, value, error):
    case[0][field] = value
    with pytest.raises(ValueError, match=error):
        check(case)


@pytest.mark.parametrize('mutation,error', [
    (lambda r: r['searches'][0].update(query=''), 'search_invalid'),
    (lambda r: r['searches'][0].update(requirements=['wrong']), 'search_invalid'),
    (lambda r: r.update(requirements=['dispatch', 'recovery']), 'search_incomplete'),
    (lambda r: r['candidates'].append(deepcopy(r['candidates'][0])), 'candidate_identity'),
    (lambda r: r['candidates'][1].update(kind='invented'), 'candidate_kind'),
    (lambda r: r['candidates'][1].update(coverage={}), 'candidate_coverage'),
    (lambda r: r['candidates'][1].update(coverage={'dispatch': 'assumed'}), 'candidate_coverage'),
    (lambda r: r['candidates'][1].update(adoption_cost=''), 'adoption_assessment_missing'),
    (lambda r: r['candidates'][1].update(official_sources=[]), 'official_sources_missing'),
    (lambda r: r['candidates'][1].update(official_sources=['file:///invented']), 'official_sources_missing'),
    (lambda r: r['candidates'].pop(0), 'current_system_not_evaluated'),
    (lambda r: r['candidates'][0].pop('rejection_reason'), 'rejection_missing'),
    (lambda r: r['candidates'][1].update(coverage={'dispatch': 'unknown'}), 'requirements_unresolved'),
])
def test_research_counterexamples(case, mutation, error):
    mutation(case[0])
    with pytest.raises(ValueError, match=error):
        check(case)


def test_existing_reuse_and_tampered_missing_evidence(case):
    case[0]['reuse'] = ['current']
    assert check(case)['status'] == 'passed'
    (case[1] / 'research.md').write_text('Rewritten after the research review')
    with pytest.raises(ValueError, match='evidence_changed'):
        check(case)
    (case[1] / 'research.md').unlink()
    with pytest.raises(ValueError, match='evidence_not_found'):
        check(case)


def test_retrospective_evaluation_blocks(case):
    with pytest.raises(ValueError, match='after_implementation'):
        check(case, implementation_started_ns=99)


@pytest.mark.parametrize('mutation,error', [
    (lambda r: r.update(custom_work=[]), 'custom_gap_unproven'),
    (lambda r: r['custom_work'][0].update(requirement='other'), 'custom_scope_invalid'),
    (lambda r: r['custom_work'][0].update(framework='unknown'), 'custom_gap_unproven'),
    (lambda r: r['candidates'][1].update(coverage={'dispatch': 'unknown'}), 'custom_gap_unproven'),
    (lambda r: r['custom_work'].append(deepcopy(r['custom_work'][0])), 'custom_scope_invalid'),
    (lambda r: r.update(reuse=['adapter']), 'reuse_invalid'),
])
def test_custom_code_needs_a_specific_demonstrated_gap(case, mutation, error):
    custom(case)
    mutation(case[0])
    with pytest.raises(ValueError, match=error):
        check(case)


def test_cli_fails_closed_and_emits_pinned_receipt(case):
    record, base, _ = case
    p = base / 'evaluation.json'
    args = [sys.executable, str(PERF / 'workload.py'), 'check-framework-evaluation',
            '--evaluation', str(p), '--work-item', 'item-1', '--scope', 'dispatch']
    assert subprocess.run(args, capture_output=True).returncode == 2
    p.write_text(json.dumps(record))
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)['evaluation_sha256'] == hashlib.sha256(p.read_bytes()).hexdigest()
    record['searches'] = []
    p.write_text(json.dumps(record))
    result = subprocess.run(args, capture_output=True, text=True)
    assert result.returncode == 2 and 'capability_search_missing' in result.stderr
    assert not text(None)
