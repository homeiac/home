"""Install the read-only health timer; never restart a processing service."""
import argparse
import hashlib
import json
from pathlib import Path
from enrichment_client import remote
from enrichment_repository import encoded,digest
from rollout_io import seal

INSTALL=r'''
import hashlib,json,os,pathlib,shlex,subprocess,sys
p=json.load(sys.stdin)
base=pathlib.Path('/var/lib/household-video/coordinator-v1/enrichment-health')
root=base/'releases'/p['revision'];root.mkdir(parents=True,exist_ok=True)
protected=['household-video-index','household-mmaction-library','household-video-rough']
def peers():
 return {n:subprocess.run(['systemctl','show',n,'-p','MainPID,ActiveState,NRestarts'],capture_output=True,text=True,check=True).stdout for n in protected}
before=peers()
for name,raw in p['files'].items():
 if pathlib.Path(name).name!=name or hashlib.sha256(raw.encode()).hexdigest()!=p['hashes'][name]:raise ValueError('monitor_source_pin')
 target=root/name
 if target.exists() and target.read_text()!=raw:raise ValueError('immutable_monitor_release')
 if not target.exists():
  with target.open('x') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
output=pathlib.Path('/var/lib/prometheus/node-exporter/video_enrichment_health.prom')
if not output.parent.is_dir():raise ValueError('existing_textfile_collector_required')
command=[p['server_python'],str(root/'monitor_enrichment.py'),'--output',str(output),'--report',str(base/'current.json')]
probe=subprocess.run(command,capture_output=True,text=True,check=True,timeout=30)
if not json.loads(probe.stdout)['up']:raise ValueError('monitor_probe_failed')
unit='video-enrichment-health'
service='[Unit]\nDescription=Read-only video enrichment health check\n[Service]\nType=oneshot\nNice=10\nUMask=0077\nTimeoutStartSec=30\nExecStart='+shlex.join(command)+'\n'
timer='[Unit]\nDescription=Check video enrichment health every 30 seconds\n[Timer]\nOnBootSec=30s\nOnUnitInactiveSec=30s\nUnit='+unit+'.service\n[Install]\nWantedBy=timers.target\n'
for suffix,text in [('service',service),('timer',timer)]:
 path=pathlib.Path('/etc/systemd/system')/(unit+'.'+suffix)
 if path.exists() and path.read_text()!=text:
  backup=root/(path.name+'.previous')
  if not backup.exists():backup.write_bytes(path.read_bytes())
 path.write_text(text)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','--now',unit+'.timer'],check=True,stdout=sys.stderr)
print(json.dumps({'revision':p['revision'],'root':str(root),'probe':json.loads(probe.stdout),'before':before,
 'after':peers(),'metrics':output.read_text(),'timer':subprocess.check_output(['systemctl','show',unit+'.timer','-p','ActiveState,NextElapseUSecMonotonic'],text=True)}))
'''


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    config=json.loads(args.config.read_bytes())
    config=config.get('transport_config',config)
    files={n:Path(__file__).with_name(n).read_text() for n in
           ('monitor_enrichment.py','enrichment_server.py','enrichment_repository.py','library_pipeline.py')}
    hashes={n:hashlib.sha256(v.encode()).hexdigest() for n,v in files.items()}
    result=remote('pumped-piglet',INSTALL,{'files':files,'hashes':hashes,'revision':digest(hashes),
                                       'server_python':config['server_python']})
    seal(args.output,encoded(result))
    print(json.dumps({'revision':result['revision'],'probe':result['probe'],
                      'protected_services_unchanged':result['before']==result['after'],'timer':result['timer']}))


if __name__=='__main__':main()
