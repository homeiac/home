"""Add qualified backends without replacing existing chunk or parent identities."""
import copy
import hashlib
import json


def encoded(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


def binding(config, runtimes):
    return hashlib.sha256(encoded({
        'backends': {name: {'execution_profile': runtimes[name]['execution_profile'],
                            'session_sha256': spec['session']['sha256']}
                     for name, spec in config['backends'].items()},
        'processing_contract': config['processing_contract'], 'policy': config['policy'],
    })).hexdigest()


def expand(old, new, runtimes, journal, reservations, *, runtime_extension=False):
    """Only change the journal configuration digest and add empty reservations."""
    names = set(old['backends'])
    if not names < set(new['backends']):
        raise ValueError('not_additive')
    if any(new['backends'][name] != old['backends'][name] for name in names):
        raise ValueError('existing_backend_changed')
    ignored={'backends'}
    if runtime_extension:
        added=set(new['backends'])-names
        if set(new['registered_backends']) != set(old['registered_backends']) | added:
            raise ValueError('registration_scope_changed')
        for key in ('backend_releases','backend_python'):
            previous=old.get(key,{})
            if set(new.get(key,{})) != set(previous) | added or any(new[key][k]!=v for k,v in previous.items()):
                raise ValueError('backend_runtime_scope_changed')
        ignored.update(('registered_backends','dispatch_release','backend_releases','backend_python'))
    if {k: v for k, v in old.items() if k not in ignored} != {k: v for k, v in new.items() if k not in ignored}:
        raise ValueError('unrelated_configuration_changed')
    if journal['binding'] != binding(old, runtimes) or set(reservations) != names:
        raise ValueError('existing_binding_changed')
    result = copy.deepcopy(journal)
    result['binding'] = binding(new, runtimes)
    expanded = {**reservations, **{name: 0 for name in set(new['backends']) - names}}
    return result, expanded
