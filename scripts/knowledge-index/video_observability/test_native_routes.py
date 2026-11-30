"""Disposable route/provenance fixtures, no real runtime/process/media access."""
import hashlib
import json
from pathlib import Path

import pytest

from .native_routes import PREPARATION_BACKENDS,load,mac,physical,validate_inventory


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value));return path


def mac_fixture(root,pending=False):
    base=root/'stage-feeder';job=base/'preparation-jobs/a/attempt'
    item={'asset':'a','owner':'owner','library':'lib','path':'original','modified':'v1','bytes':100,'external_checksum':'native'}
    version=json.dumps([item['path'],item['modified'],item['bytes'],item['external_checksum']])
    source=base/'sources'/hashlib.sha256(('a'+version).encode()).hexdigest()
    save(job/'config.json',{'preparation_single_asset':'a','preparation_job_root':str(job)})
    save(source/'selected.json',{'item':item})
    save(source/'ranges.json',{'version':hashlib.sha256(json.dumps(item,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
        'offset':40,'pending_post_access':pending,'ranges':[{'offset':0,'length':40,'sha256':'a'*64,'lock_released':100}]})
    save(base/'preparation-pool.json',{'jobs':{'a':{'state':'running','asset':'a','root':str(job),'version':version,'started':90}}})
    return source


def physical_fixture(root):
    base=root/'remote-dispatch/still-host-preparation';job=base/'jobs/job1'
    claim={'asset':'a','source_version':'v1','attempt':'one'}
    request={'backend':'still-fawn-host/cpu','claim':claim,'native':{'bytes':100}}
    path=save(job/'request.json',request);digest=hashlib.sha256(path.read_bytes()).hexdigest()
    save(base/'control/first/job.json',{'issued':{'directory':str(job),'request':str(path),'request_sha256':digest,'claim':claim}})
    save(base/'control/first/status.json',{'observed':110,'phase':'retry_wait','request':str(path)})
    save(job/'preparation-progress.json',{'observed':90,'request_sha256':digest,'offset':40,
        'confirmed_extents':[{'request_sha256':digest,'status':'complete','offset':0,'actual_bytes':40,'length':40,'sha256':'b'*64}]})
    return job


def test_registry_requires_mapping_for_new_preparation_executor():
    validate_inventory(set(PREPARATION_BACKENDS))
    with pytest.raises(ValueError,match='unmapped'):validate_inventory(set(PREPARATION_BACKENDS)|{'new-host/cpu'})
    assert 'chief-horse-host/cpu' not in PREPARATION_BACKENDS  # Compute role is not preparation registration.


def test_post_access_pending_never_becomes_verified_ready(tmp_path):
    mac_fixture(tmp_path,pending=True)
    v=mac(tmp_path,110)
    assert v['items']['retained_staged_prefix_bytes']==40
    assert 'verified_prefix_bytes' not in v['items']
    assert v['items']['post_access_pending_sources']==1
    assert 'runnable_sources' not in v['items']


def test_route_clocks_and_source_destination_do_not_mix(tmp_path):
    mac_fixture(tmp_path);physical_fixture(tmp_path)
    value=load(tmp_path,120,'pumped-piglet.maas')
    assert value['mac-cpu']['observed']==100
    assert value['still-fawn-host/cpu']['bytes']['observed']==90
    assert value['still-fawn-host/cpu']['controller']['observed']==110
    assert value['mac-cpu']['items']['verified_prefix_bytes']==40
    assert value['still-fawn-host/cpu']['bytes']['items']['verified_prefix_bytes']==40
    assert 'rates' not in str(value)  # Ledger-wide rate is not repeated under both nodes.


@pytest.mark.parametrize('bad',('wrong_backend','wrong_request','wrong_extent','wrong_claim'))
def test_physical_snapshot_binding_errors_are_isolated(tmp_path,bad):
    mac_fixture(tmp_path);job=physical_fixture(tmp_path)
    if bad=='wrong_extent':
        p=job/'preparation-progress.json';v=json.loads(p.read_text());v['confirmed_extents'][0]['offset']=1
    elif bad=='wrong_request':
        p=job/'preparation-progress.json';v=json.loads(p.read_text());v['request_sha256']='other'
    else:
        p=job/'request.json';v=json.loads(p.read_text())
        v['backend' if bad=='wrong_backend' else 'claim']='mac-cpu' if bad=='wrong_backend' else {}
    p.write_text(json.dumps(v))
    value=load(tmp_path,120,'pumped-piglet.maas')
    assert value['still-fawn-host/cpu']=={'reason':'invalid'}
    assert value['mac-cpu']['items']['verified_prefix_bytes']==40


def test_mac_wrong_version_or_contiguity_fails(tmp_path):
    source=mac_fixture(tmp_path);p=source/'ranges.json';v=json.loads(p.read_text());v['ranges'][0]['offset']=1;p.write_text(json.dumps(v))
    assert load(tmp_path,110,'pumped-piglet.maas')['mac-cpu']=={'reason':'invalid'}


def test_fresh_old_controller_does_not_bind_new_request(tmp_path):
    physical_fixture(tmp_path)
    p=tmp_path/'remote-dispatch/still-host-preparation/control/first/status.json'
    value=json.loads(p.read_text());value['request']='old-request';p.write_text(json.dumps(value))
    route=physical(tmp_path,120)
    assert 'controller' not in route and route['controller_reason']=='unbound_generation'
    assert route['bytes']['items']['verified_prefix_bytes']==40


def test_native_registry_is_consumed_and_missing_is_not_a_pass(tmp_path):
    mac_fixture(tmp_path);physical_fixture(tmp_path)
    value=load(tmp_path,120,'pumped-piglet.maas')
    assert value['_registry']['reason']=='not_provided'
    registry=save(tmp_path/'native-control/registrations.json',{'schema':'native-video-preparation-routes-v1','routes':[{'backend':b} for b in PREPARATION_BACKENDS]})
    assert load(tmp_path,120,'pumped-piglet.maas',str(registry))['_registry']['reason']=='fresh'
    value=json.loads(registry.read_text());value['routes'].append({'backend':'new-preparation-host/cpu'});registry.write_text(json.dumps(value))
    with pytest.raises(ValueError,match='unmapped'):load(tmp_path,120,'pumped-piglet.maas',str(registry))
    assert load(tmp_path,120,'different-source.maas')['mac-cpu']['reason']=='source_binding_unavailable'
