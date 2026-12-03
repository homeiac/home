"""Check scoped framework research before custom implementation, using local evidence."""
import hashlib
from pathlib import Path
from urllib.parse import urlsplit


def require(condition: object, reason: str) -> None:
    """Reject a failed gate condition with a stable diagnostic."""
    if not condition:
        raise ValueError(reason)


def text(value: object) -> bool:
    """Return whether a required text field is nonempty."""
    return isinstance(value, str) and bool(value.strip())


def evidence(ref: dict | None, base: Path) -> None:
    """Verify an archived research/probe file against its recorded digest."""
    require(isinstance(ref, dict) and text(ref.get('path')), 'framework_evidence_missing')
    path = base / ref['path']
    require(path.is_file(), 'framework_evidence_not_found')
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ref.get('sha256'),
            'framework_evidence_changed')


def check_framework_evaluation(record: dict, *, work_item: str, scope: str, at_ns: int,
                               base: Path = Path('.'),
                               implementation_started_ns: int | None = None) -> dict:
    """Validate completeness/binding, not the truth of a researcher's conclusions."""
    require(isinstance(record, dict) and type(record.get('version')) is int
            and record['version'] == 1, 'framework_evaluation_version')
    require(text(work_item) and text(scope) and record.get('work_item') == work_item
            and record.get('scope') == scope, 'framework_evaluation_scope')
    observed = record.get('evaluated_at_ns')
    require(type(observed) is int and 0 < observed <= at_ns, 'framework_evaluation_clock')
    require(implementation_started_ns is None or observed <= implementation_started_ns <= at_ns,
            'framework_evaluation_after_implementation')
    requirements = record.get('requirements')
    require(isinstance(requirements, list) and requirements and all(map(text, requirements))
            and len(set(requirements)) == len(requirements), 'framework_requirements_missing')
    required = set(requirements)
    searches = record.get('searches')
    require(isinstance(searches, list) and searches, 'framework_capability_search_missing')
    searched = set()
    for search in searches:
        require(text(search.get('query')) and isinstance(search.get('requirements'), list)
                and search['requirements'] and set(search['requirements']) <= required,
                'framework_capability_search_invalid')
        searched.update(search['requirements'])
        evidence(search.get('evidence'), base)
    require(searched == required, 'framework_capability_search_incomplete')
    candidates = record.get('candidates')
    require(isinstance(candidates, list) and candidates, 'framework_candidates_missing')
    by_id = {}
    for candidate in candidates:
        cid = candidate.get('id')
        require(text(cid) and cid not in by_id, 'framework_candidate_identity')
        require(candidate.get('kind') in ('existing', 'framework', 'custom'), 'framework_candidate_kind')
        coverage = candidate.get('coverage', {})
        require(isinstance(coverage, dict) and set(coverage) == required
                and all(v in ('supported', 'gap', 'unknown') for v in coverage.values()),
                'framework_candidate_coverage')
        require(text(candidate.get('adoption_cost')) and text(candidate.get('maintenance')),
                'framework_adoption_assessment_missing')
        evidence(candidate.get('evidence'), base)
        if candidate['kind'] == 'framework':
            sources = candidate.get('official_sources')
            require(isinstance(sources, list) and sources and all(
                isinstance(url, str) and urlsplit(url).scheme == 'https' and urlsplit(url).hostname
                for url in sources), 'framework_official_sources_missing')
        by_id[cid] = candidate
    require(any(c['kind'] == 'existing' for c in candidates), 'framework_current_system_not_evaluated')
    frameworks = {k: c for k, c in by_id.items() if c['kind'] == 'framework'}
    if not frameworks:
        evidence(record.get('no_framework_found'), base)
    selected = record.get('selected')
    require(selected in by_id and text(record.get('selection_reason'))
            and text(record.get('revisit_when')), 'framework_selection_missing')
    reuse = record.get('reuse', [])
    require(isinstance(reuse, list) and all(cid in by_id and by_id[cid]['kind'] != 'custom'
                                          for cid in reuse), 'framework_reuse_invalid')
    for cid, candidate in by_id.items():
        if cid != selected and cid not in reuse:
            require(text(candidate.get('rejection_reason')), 'framework_rejection_missing')
    supported = {r for cid in {selected, *reuse} if by_id[cid]['kind'] != 'custom'
                 for r, state in by_id[cid]['coverage'].items() if state == 'supported'}
    custom = record.get('custom_work', [])
    require(isinstance(custom, list), 'framework_custom_scope_invalid')
    gaps = set()
    for gap in custom:
        rid, cid = gap.get('requirement'), gap.get('framework')
        require(rid in required and rid not in gaps and text(gap.get('reason')),
                'framework_custom_scope_invalid')
        require((cid in frameworks and frameworks[cid]['coverage'][rid] == 'gap')
                or (not frameworks and cid is None), 'framework_custom_gap_unproven')
        evidence(gap.get('evidence'), base)
        gaps.add(rid)
    require(by_id[selected]['kind'] != 'custom' or gaps, 'framework_custom_gap_unproven')
    require(required <= supported | gaps, 'framework_requirements_unresolved')
    return {'status': 'passed', 'work_item': work_item, 'scope': scope,
            'selected': selected, 'custom_requirements': sorted(gaps),
            'evaluated_at_ns': observed, 'checked_at_ns': at_ns,
            'evidence_review_still_required': True}
