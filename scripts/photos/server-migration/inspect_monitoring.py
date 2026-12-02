"""Read Piglet's existing metric collectors and video textfile sources."""
import json
from start_handoff import remote
CODE=r'''import glob,json,pathlib,subprocess
out={'units':subprocess.check_output(['systemctl','list-timers','--all','--no-pager','--plain'],text=True),'services':subprocess.check_output(['systemctl','list-units','--all','--no-pager','--plain','*metric*','*export*'],text=True),'files':[]}
for root in ('/var/lib/node_exporter/textfile_collector','/var/lib/prometheus/node-exporter','/var/lib/prometheus/node-exporter/textfile_collector'):
 for p in pathlib.Path(root).glob('*.prom'):
  if 'video' in p.name or 'pipeline' in p.name:
   lines=p.read_text().splitlines();out['files'].append({'path':str(p),'mtime':p.stat().st_mtime,'sample':[l for l in lines if not l.startswith('#') and any(k in l for k in ('video_items{','video_exporter_timestamp','index_outbox','active_workers{'))][:15]})
out['node_exporter']=subprocess.run(['systemctl','show','prometheus-node-exporter','-p','ExecStart'],capture_output=True,text=True).stdout
print(json.dumps(out))
'''
if __name__=='__main__':print(json.dumps(remote('pumped-piglet',CODE,{})))
