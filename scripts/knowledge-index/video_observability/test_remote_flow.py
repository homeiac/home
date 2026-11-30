"""Synthetic authority joins and failure boundaries; no remote requests."""
import hashlib
import json
from pathlib import Path
import pytest
from . import remote_flow as m


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(value).encode();path.write_bytes(raw);return hashlib.sha256(raw).hexdigest()


def job(root,backend='chief-horse-host/cpu',name='job'):
    base=root/name
    digest=save(base/'package/job/request.json',{'backend':backend})
    save(base/'fleet-control/identity.json',{'run_id':'run','initialized':True,'unit':'evidence-job-run','request_sha256':digest})
    save(base/'fleet-control/status.json',{'run_id':'run','at':99,'unit':{'Id':'evidence-job-run.service','MainPID':'123','ActiveState':'active','LoadState':'loaded'}})
    return {'base':str(base),'backend':backend,'request_sha256':digest,'phase':'running'}


def test_service_request_run_unit_join(tmp_path):
    row=job(tmp_path)
    assert m.service(Path(row['base']),tmp_path,row['backend'],row['request_sha256'])['count']==1
    for field in ('run_id','unit'):
        p=Path(row['base'])/'fleet-control/status.json';v=json.loads(p.read_text());v[field]='wrong';save(p,v)
        with pytest.raises((ValueError,TypeError)):m.service(Path(row['base']),tmp_path,row['backend'],row['request_sha256'])
        row=job(tmp_path)
    with pytest.raises(ValueError):m.service(Path(row['base']),tmp_path,'pve-vm107/cpu',row['request_sha256'])


def test_partial_sibling_is_lower_bound_not_full_occupancy(tmp_path):
    first=job(tmp_path);second=job(tmp_path,name='other');(tmp_path/'other/fleet-control/status.json').unlink()
    save(tmp_path/'remote-dispatch/native-fleet-control/ledger.json',{'observed':99,'jobs':{'1':first,'2':second}})
    value=m.fleet(tmp_path,lambda:100)[('remote_service','chief-horse-host/cpu')]
    assert value['state']=='remote_service_partial'
    assert value['items']=={'observed_services':1,'observed_service_records':1,'missing_service_observations':1}
    assert 'active_processes' not in value['items']


def test_no_selected_jobs_does_not_mean_idle(tmp_path):
    save(tmp_path/'remote-dispatch/native-fleet-control/ledger.json',{'observed':99,'jobs':{}})
    data=m.fleet(tmp_path,lambda:100)
    assert data[('remote_service','pve-vm107/cpu')]=={'reason':'service_observation_missing'}
    assert data[('remote_control','pve-vm107/cpu')]['state']=='remote_observation_missing'


def test_stale_service_is_not_renewed_by_ledger(tmp_path):
    row=job(tmp_path)
    save(tmp_path/'remote-dispatch/native-fleet-control/ledger.json',{'observed':199,'jobs':{'1':row}})
    assert m.fleet(tmp_path,lambda:200)[('remote_service',row['backend'])]['reason']=='service_observation_missing'


def adopter(root,phase='watching'):
    progress={'observed':99,'phase':phase,'active_pid':None,'started':80}
    active={'observed':98,'pid':None,'all_reaped':True}
    if phase=='adopting':
        progress['active_pid']=123;active={'observed':98,'pid':123,'all_reaped':False,'started':95}
    save(root/'remote-adopter/progress.json',progress);save(root/'remote-adopter/active.json',active)
    return progress,active


@pytest.mark.parametrize('phase,count',[('watching',0),('adopting',1)])
def test_adopter_uses_polled_child_and_reaped_state(tmp_path,phase,count):
    adopter(tmp_path,phase)
    assert m.adopter(tmp_path,lambda:100)['items']['active_processes']==count


@pytest.mark.parametrize('change',[{'pid':456},{'started':79},{'observed':None},{'all_reaped':True}])
def test_adopter_cross_generation_or_launch_intent_rejected(tmp_path,change):
    _,active=adopter(tmp_path,'adopting');active.update(change);save(tmp_path/'remote-adopter/active.json',active)
    with pytest.raises((ValueError,TypeError)):m.adopter(tmp_path,lambda:100)


def test_optional_failure_does_not_erase_adopter(tmp_path):
    adopter(tmp_path)
    assert m.load(tmp_path,lambda:100)[('remote_adoption','library')]['items']['active_processes']==0


def test_physical_current_request_selector_and_export_chain(tmp_path):
    from .test_native_routes import registry_fixture, physical_fixture
    registry=registry_fixture(tmp_path)
    # The independent registry pins the service's selected config bytes.
    reg=json.loads(registry.read_text())
    route=next(r for r in reg['routes'] if r['backend']=='still-fawn-host/cpu')
    cfg_path=Path(route['authority']['registration_config'])
    cfg=json.loads(cfg_path.read_text());cfg['consumer']={'consumer_root':str(tmp_path/'consumers')}
    route['authority']['registration_config_sha256']=save(cfg_path,cfg);save(registry,reg)
    prep=physical_fixture(tmp_path);request=json.loads((prep/'request.json').read_text())
    request['request_id']='a'*32;digest=save(prep/'request.json',request)
    env_path=tmp_path/'remote-dispatch/still-host-preparation/control/first/job.json'
    env=json.loads(env_path.read_text());env['issued']['request_sha256']=digest;save(env_path,env)
    row=job(tmp_path,'still-fawn-host/cpu','consumers/'+'a'*32);base=Path(row['base'])
    native=json.loads((base/'package/job/request.json').read_text());native['claim']=request['claim']
    exported=save(base/'package/job/request.json',native)
    identity=json.loads((base/'fleet-control/identity.json').read_text());identity['request_sha256']=exported
    save(base/'fleet-control/identity.json',identity)
    save(base/'export-intent.json',{'preparation_request_sha256':digest})
    save(base/'prepared.json',{'request_sha256':exported})
    assert m.physical(tmp_path,str(registry),lambda:100)['items']['observed_services']==1
    save(base/'export-intent.json',{'preparation_request_sha256':'old-preparation'})
    with pytest.raises(ValueError,match='consumer_binding'):m.physical(tmp_path,str(registry),lambda:100)


def test_stopped_adopter_does_not_look_like_active_watcher(tmp_path):
    progress,_=adopter(tmp_path)
    progress['stopped']=True;save(tmp_path/'remote-adopter/progress.json',progress)
    value=m.adopter(tmp_path,lambda:100)
    assert value['state']=='stopped' and value['items']['active_processes']==0
