"""Bounded migration prerequisites; do not scan media or change services."""
import concurrent.futures
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[3]
INVENTORY=(ROOT/'proxmox/inventory.txt').read_text()
def ssh(host):
    address=re.search(r'^([0-9.]+)\s+# '+host+r'\s*$',INVENTORY,re.M).group(1)
    return ['ssh','-o','BatchMode=yes','-o','ConnectTimeout=5','-o','HostName='+address,'-o','HostKeyAlias='+host+'.maas','root@'+host+'.maas']
SOURCE=r'''import json,pathlib,subprocess,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');cfg=json.loads((s/'provider-config.json').read_bytes());owner=json.loads(pathlib.Path(cfg['owner']['path']).read_bytes());ctx=json.loads(pathlib.Path(owner['config']).read_bytes());runtime=pathlib.Path(ctx['runtime'])
out={'observed':time.time(),'runtime':str(runtime),'config_root':cfg['root'],'units':{},'paths':{}}
for name in ('chunks','mac-dispatch','source','index','adopter'):
 unit='household-video-'+name+'.service';out['units'][name]=subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','-p','MainPID','-p','KillMode','-p','TimeoutStopUSec','-p','ExecStart','-p','Environment'],text=True)
for p in (s,runtime,pathlib.Path('/var/tmp/photo-geometry-20261129-v1/bundle/site'),pathlib.Path('/var/tmp/household-video-decoder-1baa4ab43583a6c9')):
 out['paths'][str(p)]={'exists':p.exists(),'resolved':str(p.resolve())}
status=json.loads((s/'status.json').read_bytes());out['status']={k:status.get(k) for k in ('phase','observed','pid')};out['status']['occupied']=status.get('snapshot',{}).get('occupied_or_unknown')
out['adopter']=json.loads((s/'adopter-status.json').read_bytes()) if (s/'adopter-status.json').exists() else None
print(json.dumps(out))
'''
DEST=r'''import json,pathlib,subprocess,time
out={'observed':time.time()}
for name,args in {'storage':['zfs','list','-p','-o','name,used,available,mountpoint'],'disk':['df','-P','/var/lib','/local-2TB-zfs'],'programs':['sh','-c','command -v python3; command -v rsync; command -v systemd-run'],'units':['systemctl','list-units','--all','household-video-*','--no-pager']}.items():
 r=subprocess.run(args,capture_output=True,text=True,timeout=10);out[name]={'exit':r.returncode,'stdout':r.stdout,'stderr':r.stderr}
out['existing']={p:pathlib.Path(p).exists() for p in ('/var/lib/household-video/coordinator-v1/ACTIVE','/Users/kumagopa/Library/Application Support/photo-memory-acceptance/cricket-discovery/2026-11-30/temporal-runtime-001/queue.sqlite3')}
print(json.dumps(out))
'''
def check(pair):
 host,code=pair;r=subprocess.run(ssh(host)+['python3 -'],input=code,text=True,capture_output=True,timeout=30);return host,json.loads(r.stdout) if not r.returncode else {'exit':r.returncode,'stderr':r.stderr}
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:result=dict(pool.map(check,[('still-fawn',SOURCE),('pumped-piglet',DEST)]))
Path('/private/tmp/video-piglet-migration-inspect.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
