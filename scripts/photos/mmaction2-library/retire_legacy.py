"""Disable only superseded action/face backfills; preserve rough indexing and evidence."""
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
units=['household-mmaction-library.service','household-mmaction-faces.service','household-mmaction-metrics.service']
def status(unit):
 return subprocess.run(['systemctl','show',unit,'--property=MainPID,NRestarts,ActiveState,SubState,UnitFileState'],check=True,capture_output=True,text=True).stdout
protected=['household-video-rough.service']
before={u:status(u) for u in protected}
for unit in units:
 (run/(unit+'.status')).write_text(status(unit))
 source=pathlib.Path('/etc/systemd/system')/unit
 if source.exists():(run/unit).write_bytes(source.read_bytes())
marker=base/'legacy-enrichment-disabled';marker.write_text(json.dumps(packet)+'\n')
for unit in units:
 drop=pathlib.Path('/etc/systemd/system')/(unit+'.d');drop.mkdir(exist_ok=True)
 (drop/'20-rough-only.conf').write_text('[Unit]\nConditionPathExists=!'+str(marker)+'\n')
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','disable','--now','--no-block',*units],check=True,capture_output=True,text=True)
result={'observed':time.time(),'backup':str(run),'protected_before':before,'protected_after':{u:status(u) for u in protected},'legacy':{u:status(u) for u in units},'policy':packet}
(run/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
'''
if __name__ == '__main__':
 policy=json.loads((Path(__file__).resolve().parents[1]/'workload-policy.json').read_bytes())
 print(json.dumps(remote('pumped-piglet',CODE,policy)))
