"""Install only the separate read-only finite-slice metrics timer."""
import argparse,json,time
from pathlib import Path
from enrichment_stages import NODES,EDGES
from rollout_io import pin,seal
from rollout_contract import encoded
from general_context import remote

INSTALL=r'''
import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);config=p['config'];root=pathlib.Path(config['server_root'])/'general-stage-metrics'/p['revision']
root.mkdir(parents=True,exist_ok=True)
before=subprocess.run(['systemctl','show','household-video-rough.service','--property=MainPID,ActiveState,SubState,NRestarts'],capture_output=True,text=True,check=True).stdout
for name,raw in p['files'].items():
 if pathlib.Path(name).name!=name or hashlib.sha256(raw.encode()).hexdigest()!=p['hashes'][name]:raise ValueError('metrics_file')
 path=root/name
 if path.exists() and path.read_text()!=raw:raise ValueError('immutable_metrics')
 path.write_text(raw)
output=pathlib.Path('/var/lib/prometheus/node-exporter/household_general_thin.prom')
if not output.parent.is_dir():raise ValueError('existing_collector_required')
command=[config['server_python'],str(root/'general_stage_metrics.py'),'--selection',str(root/'selection.json'),'--server-code',str(pathlib.Path(config['server_script']).parent),'--output',str(output)]
subprocess.run(command,check=True,stdout=sys.stderr)
unit='video-general-thin-metrics'
service='[Unit]\nDescription=Read-only four-video thin-slice status\n[Service]\nType=oneshot\nNice=10\nUMask=0022\nExecStart='+' '.join(command)+'\n'
timer='[Unit]\nDescription=Refresh saved thin-slice status\n[Timer]\nOnBootSec=30s\nOnUnitInactiveSec=30s\nUnit='+unit+'.service\n[Install]\nWantedBy=timers.target\n'
for suffix,text in [('service',service),('timer',timer)]:
 path=pathlib.Path('/etc/systemd/system')/(unit+'.'+suffix)
 if path.exists() and path.read_text()!=text:
  old=root/(unit+'.'+suffix+'.previous')
  if not old.exists():old.write_bytes(path.read_bytes())
 path.write_text(text)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','--now',unit+'.timer'],check=True,stdout=sys.stderr)
after=subprocess.run(['systemctl','show','household-video-rough.service','--property=MainPID,ActiveState,SubState,NRestarts'],capture_output=True,text=True,check=True).stdout
print(json.dumps({'revision':p['revision'],'root':str(root),'observed':__import__('time').time(),'protected_daemon_before':before,'protected_daemon_after':after,'compute_restarted':False,'metrics':output.read_text()}))
'''

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('outcome',type=Path);parser.add_argument('--config',required=True,type=Path);args=parser.parse_args()
    outcome=json.loads(args.outcome.read_bytes())
    selection={'items':[{'run':r['publication']['run'],'projection_sha256':r['projection_sha256'],'trace_id':r['trace_id'],'published_at':r['publication']['observed']} for r in outcome['items']],
               'nodes':NODES,'edges':EDGES,'outcome_sha256':pin(args.outcome),'scale':False}
    if len(selection['items'])!=4 or len({r['run'] for r in selection['items']})!=4:raise ValueError('four_distinct_runs_required')
    import hashlib
    files={'general_stage_metrics.py':Path(__file__).with_name('general_stage_metrics.py').read_text(),'selection.json':encoded(selection).decode()}
    hashes={k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()};revision=hashlib.sha256(encoded(hashes)).hexdigest()
    result=remote('pumped-piglet',INSTALL,{'config':json.loads(args.config.read_bytes()),'files':files,'hashes':hashes,'revision':revision})
    seal(args.outcome.parent/('metrics-install-'+revision+'.json'),encoded(result));print(json.dumps({'revision':revision,'protected_daemon_unchanged':result['protected_daemon_before']==result['protected_daemon_after']}))
