"""Read authenticated etcd health using checksum-verified upstream etcdctl only.

Run inside a control-plane guest. Never copies credentials or writes etcd data.
"""
import hashlib,io,json,os,subprocess,tarfile,time,urllib.request
from pathlib import Path
version='v3.6.6';name='etcd-'+version+'-linux-amd64.tar.gz';base='https://github.com/etcd-io/etcd/releases/download/'+version+'/'
root=Path('/var/tmp/k3s-diagnostics')/version;root.mkdir(parents=True,exist_ok=True)
binary=root/'etcdctl'
if not binary.exists():
    sums=urllib.request.urlopen(base+'SHA256SUMS',timeout=15).read().decode()
    expected=next(l.split()[0] for l in sums.splitlines() if l.split()[-1].lstrip('*')==name)
    raw=urllib.request.urlopen(base+name,timeout=30).read()
    if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('etcdctl_archive_digest')
    with tarfile.open(fileobj=io.BytesIO(raw),mode='r:gz') as archive:
        payload=archive.extractfile('etcd-'+version+'-linux-amd64/etcdctl').read()
    binary.write_bytes(payload);binary.chmod(0o700)
tls=Path('/var/lib/rancher/k3s/server/tls/etcd')
args=[str(binary),'--cacert='+str(tls/'server-ca.crt'),'--cert='+str(tls/'server-client.crt'),'--key='+str(tls/'server-client.key'),'--endpoints='+','.join('https://'+h+':2379' for h in ('192.168.4.210','192.168.4.212','192.168.4.193','192.168.4.192')),'--command-timeout=5s','--dial-timeout=3s','-w','json']
out={'observed':time.time()}
for name,cmd in [('status',['endpoint','status']),('health',['endpoint','health']),('alarms',['alarm','list'])]:
    r=subprocess.run(args+cmd,capture_output=True,text=True,timeout=25);out[name]={'exit':r.returncode,'out':r.stdout,'err':r.stderr[-2500:]}
print(json.dumps(out))
