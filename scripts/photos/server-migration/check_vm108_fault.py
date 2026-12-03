"""Read VM108 KVM fault and backup overlap evidence; never touch passed-through devices."""
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import datetime,json,pathlib,subprocess,time
out={'observed':time.time(),'commands':[]}
start=int(datetime.datetime.fromisoformat('2026-12-03T07:15:00+00:00').timestamp());end=start+3600
commands=[['journalctl','-k','--no-pager','--since','2026-12-03 07:15:00 UTC','--until','2026-12-03 08:15:00 UTC','--grep','kvm|KVM|vfio|IOMMU|iommu|Hardware Error|oom|Out of memory|MCE'],
 ['pvesh','get','/nodes/still-fawn/tasks','--since',str(start),'--until',str(end),'--typefilter','vzdump','--output-format','json'],
 ['qm','config','108']]
for command in commands:
 p=subprocess.run(command,text=True,capture_output=True,timeout=10);out['commands'].append({'argv':command[:5],'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
path=pathlib.Path('/etc/pve/jobs.cfg');out['backup_jobs']=[]
if path.exists():
 for stanza in path.read_text().strip().split('\n\n'):
  lines=stanza.splitlines()
  if not lines or not lines[0].startswith('vzdump:'):continue
  fields={'id':lines[0].split(':',1)[1].strip()}
  for line in lines[1:]:
   parts=line.strip().split(None,1)
   if len(parts)==2 and parts[0] in ('vmid','exclude','all','mode','schedule','node','storage','enabled'):fields[parts[0]]=parts[1]
  out['backup_jobs'].append(fields)
log=pathlib.Path('/var/log/vzdump/qemu-108.log')
if log.is_file():out['last_backup_log_tail']=log.read_text(errors='replace')[-5000:]
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('still-fawn',READ,{})
    path=Path('/private/tmp/video-vm108-fault.json');path.write_text(json.dumps(result,indent=2))
    print(json.dumps(result))
