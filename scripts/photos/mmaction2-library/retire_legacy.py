"""Disable the approved competing backfills; preserve rough indexing and all evidence."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

CODE = r'''
import json,pathlib,subprocess,time
packet=json.load(__import__('sys').stdin)
if packet['legacy_enrichment_enabled'] is not False or packet['rough_indexing_enabled'] is not True:
 raise ValueError('rough_only_policy_required')
base=pathlib.Path('/var/lib/household-video/coordinator-v1/workload-policy');base.mkdir(exist_ok=True)
run=base/str(time.time_ns());run.mkdir()
units=packet.get('retired_host_services',['household-mmaction-library.service','household-mmaction-faces.service','household-mmaction-metrics.service'])
protected=packet.get('preserved_host_services',['household-video-rough.service'])
if any(not u.endswith('.service') or '/' in u or u in protected for u in units):raise ValueError('invalid_retirement_unit')
def status(unit):
 return subprocess.run(['systemctl','show',unit,'--property=MainPID,NRestarts,ActiveState,SubState,UnitFileState'],check=True,capture_output=True,text=True).stdout
before={u:status(u) for u in protected}
for unit in units:
 (run/(unit+'.status')).write_text(status(unit))
 source=pathlib.Path('/etc/systemd/system')/unit
 if source.exists():(run/unit).write_bytes(source.read_bytes())
marker=base/'legacy-enrichment-disabled';marker.write_text(json.dumps(packet)+'\n')
# Existing restricted installers own these flags; match their desired disabled state.
for label,path in [('caption','/opt/knowledge-index/caption-gitops/config.json'),('audio','/opt/knowledge-index/audio-story/config.json')]:
 target=pathlib.Path(path)
 if target.exists():
  old=target.read_bytes();(run/(label+'-config.json')).write_bytes(old)
  value=json.loads(old);value['enabled']=False
  temp=target.with_name(target.name+'.rough-only-tmp');temp.write_text(json.dumps(value,indent=2)+'\n');temp.replace(target)
for unit in units:
 drop=pathlib.Path('/etc/systemd/system')/(unit+'.d');drop.mkdir(exist_ok=True)
 (drop/'20-rough-only.conf').write_text('[Unit]\nConditionPathExists=!'+str(marker)+'\n')
subprocess.run(['systemctl','daemon-reload'],check=True)
loaded=[u for u in units if subprocess.run(['systemctl','show',u,'--property=LoadState','--value'],capture_output=True,text=True).stdout.strip()=='loaded']
subprocess.run(['systemctl','disable','--now','--no-block',*loaded],check=True,capture_output=True,text=True)
for u in units:
 timer=u.removesuffix('.service')+'.timer'
 if subprocess.run(['systemctl','show',timer,'--property=LoadState','--value'],capture_output=True,text=True).stdout.strip()=='loaded':
  (run/(timer+'.status')).write_text(status(timer))
  source=pathlib.Path('/etc/systemd/system')/timer
  if source.exists():(run/timer).write_bytes(source.read_bytes())
  subprocess.run(['systemctl','disable','--now',timer],check=True,capture_output=True,text=True)
result={'observed':time.time(),'backup':str(run),'protected_before':before,'protected_after':{u:status(u) for u in protected},'legacy':{u:status(u) for u in units},'policy':packet}
(run/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
'''
if __name__ == '__main__':
 policy=json.loads((Path(__file__).resolve().parents[1]/'workload-policy.json').read_bytes())
 print(json.dumps(remote('pumped-piglet',CODE,policy)))
