"""Read the optional Mac dispatcher update and drain without workload actions."""
import json
from pathlib import Path
import shlex
import subprocess
import plistlib
agent=plistlib.loads((Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist').read_bytes());cfg=json.loads(Path(agent['ProgramArguments'][-1]).read_bytes())
code=r'''import json,pathlib,subprocess,time
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mac-slave');updates=[]
for folder in sorted((root/'updates').iterdir(),key=lambda p:p.stat().st_mtime)[-3:]:
 log=folder/'update.log';updates.append({'id':folder.name,'tail':log.read_text()[-1500:] if log.exists() else None,'unit':subprocess.run(['systemctl','show','household-video-mac-upgrade-'+folder.name[:12],'-p','ActiveState','-p','SubState','-p','ExecMainStatus'],capture_output=True,text=True).stdout})
state=json.loads((root/'schedule/scheduler.json').read_bytes());pending=[{'parent':p['enrollment_id'],'parent_state':p['state'],'parent_error':p.get('error'),'recovery':str(p.get('recovery'))[:200],**{k:c.get(k) for k in ('operation_id','state','error','hold','retry_at','compute_reaped')}} for p in state['parents'] for c in p['children'] if c['state']!='no_interval' and not c.get('compute_reaped')]
print(json.dumps({'pending':pending,'observed':time.time(),'updates':updates,'dispatcher':subprocess.check_output(['systemctl','show','household-video-mac-dispatch','-p','ActiveState','-p','SubState','-p','MainPID','-p','ExecStart'],text=True),'drain':(root/'DRAIN').exists()}))
'''
r=subprocess.run(cfg['ssh']+[shlex.join(['/usr/bin/python3','-c',code])],capture_output=True,text=True,check=True,timeout=30);print(r.stdout)
