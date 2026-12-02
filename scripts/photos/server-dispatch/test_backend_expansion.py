"""Verify additive deployment preserves in-flight ownership and rejects drift."""
import copy
import pytest
from backend_expansion import binding, expand


def fixture():
    old = {'backends': {'a': {'session': {'sha256': 'a'}, 'offered_increment': 2}}, 'policy': {'claim_seconds': 120}, 'processing_contract': {'samples': 8}}
    new = copy.deepcopy(old)
    new['backends']['b'] = {'session': {'sha256': 'b'}, 'offered_increment': 2}
    runtimes = {'a': {'execution_profile': 'pa'}, 'b': {'execution_profile': 'pb'}}
    journal = {'binding': binding(old, runtimes), 'parents': [{'claim': 'owned', 'children': [{'attempt': 'active'}]}]}
    return old, new, runtimes, journal, {'a': 1}


def test_preserves_all_inflight_work():
    old, new, rt, journal, reservations = fixture()
    result, counts = expand(old, new, rt, journal, reservations)
    assert result['parents'] == journal['parents']
    assert counts == {'a': 1, 'b': 0}
    assert result['binding'] == binding(new, rt)
    assert journal['binding'] == binding(old, rt)


@pytest.mark.parametrize('change', ['existing', 'policy', 'journal', 'reservations'])
def test_rejects_unrelated_changes(change):
    old, new, rt, journal, reservations = fixture()
    if change == 'existing': new['backends']['a']['offered_increment'] = 3
    if change == 'policy': new['policy']['claim_seconds'] = 600
    if change == 'journal': journal['binding'] = 'changed'
    if change == 'reservations': reservations['unknown'] = 1
    with pytest.raises(ValueError): expand(old, new, rt, journal, reservations)


def test_runtime_extension_only_applies_to_added_backend():
    old,new,rt,journal,reservations=fixture()
    old['registered_backends']=['a'];new['registered_backends']=['a','b']
    new.update(dispatch_release={'path':'new'},backend_releases={'b':{'path':'new'}},backend_python={'b':'new-python'})
    assert expand(old,new,rt,journal,reservations,runtime_extension=True)[1]=={'a':1,'b':0}
    new['backend_python']['a']='changed-old-python'
    with pytest.raises(ValueError,match='runtime_scope'):expand(old,new,rt,journal,reservations,runtime_extension=True)
