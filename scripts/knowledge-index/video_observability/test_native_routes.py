"""Disposable route/provenance fixtures, no real runtime/process/media access."""
import hashlib
import json
import plistlib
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


def registry_fixture(root):
    mac_config=save(root/'releases/mac/config.json',{'runtime':str(root),'source_host':'root@pumped-piglet.maas'})
    mac_plist=root/'mac.plist';mac_plist.write_bytes(plistlib.dumps({'Label':'mac-source','ProgramArguments':['/usr/bin/python3','-m','cricket.feed_supervisor','--config',str(mac_config)]}))
    owner=save(root/'releases/physical/owner.json',{'backend':'still-fawn-host/cpu','cache_host':'still-fawn.maas','cache_root':'/cache','source_service_plist':str(mac_plist)})
    physical_config=save(root/'releases/physical/config.json',{'owner_config':str(owner),'owner_config_sha256':hashlib.sha256(owner.read_bytes()).hexdigest()})
    physical_plist=root/'physical.plist';physical_plist.write_bytes(plistlib.dumps({'Label':'physical-source','ProgramArguments':['/usr/bin/python3','-m','photo_geometry.remote_preparation_service','--config',str(physical_config)]}))
    routes=[]
    for id,backend,cfg,plist,label,destination in (
        ('piglet-to-mac-originals','mac-cpu',mac_config,mac_plist,'mac-source',{'host':'local-mac','kind':'verified_local_cache','root':str(root/'stage-feeder')}),
        ('piglet-to-still-host-originals','still-fawn-host/cpu',physical_config,physical_plist,'physical-source',{'host':'still-fawn.maas','kind':'verified_remote_cache','root':'/cache'})):
        authority={'registration_config':str(cfg),'registration_config_sha256':hashlib.sha256(cfg.read_bytes()).hexdigest(),
                   'launch_agent':str(plist),'service_label':label,'config_selector':{'argument':'--config'}}
        if backend!='mac-cpu':authority['destination_selector']={'config_field':'owner_config','sha256_field':'owner_config_sha256','backend_field':'backend','host_field':'cache_host','root_field':'cache_root'}
        routes.append({'id':id,'backend':backend,'kind':'original_preparation','source':{'host':'pumped-piglet.maas','kind':'authorized_original'},'destination':destination,'authority':authority})
    return save(root/'native-control/registrations.json',{'schema':'native-video-preparation-routes-v1','routes':routes,'cache_upload_classification':{'kind':'cache_upload','included_in_original_preparation':False}})


def test_native_registry_is_consumed_and_missing_is_not_a_pass(tmp_path):
    mac_fixture(tmp_path);physical_fixture(tmp_path)
    value=load(tmp_path,120,'pumped-piglet.maas')
    assert value['_registry']['reason']=='not_provided'
    registry=registry_fixture(tmp_path)
    assert load(tmp_path,120,'pumped-piglet.maas',str(registry))['_registry']['reason']=='fresh'
    value=json.loads(registry.read_text());value['routes'].append({**value['routes'][0],'id':'another-route-on-same-backend'});registry.write_text(json.dumps(value))
    with pytest.raises(ValueError,match='unmapped'):load(tmp_path,120,'pumped-piglet.maas',str(registry))
    assert load(tmp_path,120,'different-source.maas')['mac-cpu']['reason']=='source_binding_unavailable'


@pytest.mark.parametrize('failure',('duplicate_id','source','destination','changed_config','upload_misclassified','service_label','service_module'))
def test_registry_identity_selectors_and_transport_classification_fail_closed(tmp_path,failure):
    from .native_routes import validate_registry
    p=registry_fixture(tmp_path);v=json.loads(p.read_text());row=v['routes'][0]
    if failure=='duplicate_id':v['routes'].append(row)
    elif failure=='source':row['source']['host']='wrong-originals'
    elif failure=='destination':row['destination']['host']='wrong-cache'
    elif failure=='changed_config':Path(row['authority']['registration_config']).write_text('{}')
    elif failure=='upload_misclassified':v['cache_upload_classification']['included_in_original_preparation']=True
    elif failure=='service_label':row['authority']['service_label']='other'
    else:
        plist=Path(row['authority']['launch_agent']);data=plistlib.loads(plist.read_bytes());data['ProgramArguments'][2]='unrelated.module';plist.write_bytes(plistlib.dumps(data))
    with pytest.raises(ValueError):validate_registry(v,tmp_path)


def test_cache_upload_is_explicitly_not_an_original_preparation_worker(tmp_path):
    from .native_routes import validate_registry
    p=registry_fixture(tmp_path);v=json.loads(p.read_text());v['routes'].append({'id':'mac-cache-to-chief','kind':'cache_upload','backend':'chief-horse-host/cpu'})
    validate_registry(v,tmp_path)


def test_unrelated_pool_heartbeat_does_not_erase_bound_prefix(tmp_path,monkeypatch):
    from . import native_routes as module
    mac_fixture(tmp_path)
    original=module.read
    def read_with_heartbeat(path,*args,**kwargs):
        result=original(path,*args,**kwargs)
        if path.name=='ranges.json':
            pool=tmp_path/'stage-feeder/preparation-pool.json';value=json.loads(pool.read_text())
            value['prepared_source_flow_state']={'unrelated_observed':109};save(pool,value)
        return result
    monkeypatch.setattr(module,'read',read_with_heartbeat)
    result=module.mac(tmp_path,110)
    assert result['items']['verified_prefix_bytes']==40
    assert result['observed']==100  # Pool save cannot refresh the bytes' own clock.


@pytest.mark.parametrize('change,reason',[('token','pool_changed'),('active_limit','job_bound')])
def test_changed_active_pool_identity_still_rejects_snapshot(tmp_path,monkeypatch,change,reason):
    from . import native_routes as module
    mac_fixture(tmp_path);original=module.read
    def change_active_generation(path,*args,**kwargs):
        result=original(path,*args,**kwargs)
        if path.name=='ranges.json':
            pool=tmp_path/'stage-feeder/preparation-pool.json';value=json.loads(pool.read_text())
            if change=='token':value['jobs']['a']['token']='new-attempt'
            else:value['jobs']={str(i):dict(value['jobs']['a']) for i in range(65)}
            save(pool,value)
        return result
    monkeypatch.setattr(module,'read',change_active_generation)
    with pytest.raises(ValueError,match=reason):module.mac(tmp_path,110)
