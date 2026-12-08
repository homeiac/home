"""Trace the PostgreSQL local-path volume to its virtual and physical disks."""
import argparse
import json
import subprocess
from pathlib import Path

from query_video_example import remote

DISK_SAMPLE = r'''
import json,pathlib,time

def snapshot():
    return {p[2]:[int(v) for v in p[3:14]] for line in pathlib.Path('/proc/diskstats').read_text().splitlines()
            if len(p:=line.split())>=14}

def sample(devices):
    before=snapshot()
    start=time.monotonic()
    time.sleep(6)
    after=snapshot()
    interval=time.monotonic()-start
    values={}
    for device in devices:
        if device not in before or device not in after:continue
        d=[y-x for x,y in zip(before[device],after[device])]
        operations=d[0]+d[4]
        values[device]={'interval_seconds':round(interval,2),'io_operations':operations,
                        'read_MiB_per_second':round(d[2]*512/interval/1048576,2),
                        'write_MiB_per_second':round(d[6]*512/interval/1048576,2),
                        'busy_percent':round(d[9]/interval/10,2),
                        'average_queue':round(d[10]/interval/1000,3),
                        'read_wait_ms':round(d[3]/d[0],2) if d[0] else None,
                        'write_wait_ms':round(d[7]/d[4],2) if d[4] else None}
    return values

def io_pressure():
    point=pathlib.Path('/proc/pressure/io')
    return point.read_text().strip() if point.exists() else None
'''
GUEST = DISK_SAMPLE + r'''
import re,subprocess,sys
path=sys.argv[1]
mount=json.loads(subprocess.check_output(['findmnt','-J','-T',path,'-o','SOURCE,TARGET,FSTYPE'],text=True))['filesystems'][0]
source=mount['source'].split('[',1)[0]
tree=json.loads(subprocess.check_output(['lsblk','-s','-J','-o','NAME,KNAME,PATH,TYPE,HCTL,SIZE',source],text=True))['blockdevices']
def walk(items):
    for row in items:
        yield row
        yield from walk(row.get('children',[]))
disks=[d for d in walk(tree) if d['type']=='disk']
kernel=subprocess.run(['dmesg','--level=err,crit,alert,emerg'],capture_output=True,text=True)
errors=[line for line in kernel.stdout.splitlines() if re.search(r'I/O error|blk_update_request|EXT4-fs error|XFS.*(corrupt|error)|Buffer I/O',line,re.I)]
print(json.dumps({'mount':mount,'capacity':subprocess.check_output(['df','-hP',path],text=True).splitlines()[-1],
                  'guest_disks':disks,'device_sample':sample([d['kname'] for d in disks]),
                  'io_pressure':io_pressure(),'kernel_storage_errors':len(errors) if not kernel.returncode else None}))
'''
HOST = DISK_SAMPLE + r'''
import re,subprocess,sys
p=json.load(sys.stdin)
def output(args):
    return subprocess.check_output(args,text=True,timeout=20)
vm=str(p['vm'])
config=output(['qm','config',vm])
guest=json.loads(output(['qm','guest','exec',vm,'--','python3','-c',p['guest'],p['path']]))
if guest.get('exitcode')!=0:raise RuntimeError('VM guest storage diagnostic failed')
guest=json.loads(guest['out-data'])
disks=guest['guest_disks']
ports={int(d['hctl'].split(':')[2]) for d in disks if d.get('hctl')}
if not ports or len(ports)!=len(disks):
    raise RuntimeError('Could not confirm the SCSI ports backing PostgreSQL')
backing={}
for port in sorted(ports):
    match=re.search(r'^scsi'+str(port)+r': ([^,\n]+)',config,re.M)
    if not match:raise RuntimeError('VM storage mapping did not match its SCSI port')
    volume=match[1]
    storage=volume.split(':',1)[0]
    definition=json.loads(output(['pvesh','get','/storage/'+storage,'--output-format','json']))
    if definition['type']!='zfspool':raise RuntimeError('Unexpected backing storage type: '+definition['type'])
    pool=definition['pool'].split('/')[0]
    status=output(['zpool','status','-PL',pool])
    devices=sorted(set(re.findall(r'/dev/(nvme\d+n\d+|sd[a-z]+)(?:p?\d+)?\s+',status)))
    if not devices:raise RuntimeError('Could not confirm the physical ZFS devices')
    hardware=json.loads(output(['lsblk','-d','-J','-o','NAME,MODEL,SIZE,TRAN,ROTA',*('/dev/'+d for d in devices)]))['blockdevices']
    smart={}
    for d in devices:
        try:
            a=subprocess.run(['smartctl','-H','-A','-j','/dev/'+d],capture_output=True,text=True,timeout=8)
        except FileNotFoundError:
            smart[d]=None
            continue
        data=json.loads(a.stdout or '{}')
        nvme=data.get('nvme_smart_health_information_log',{})
        smart[d]={'passed':data.get('smart_status',{}).get('passed'),
                  'critical_warning':nvme.get('critical_warning'),'media_errors':nvme.get('media_errors'),
                  'error_log_entries':nvme.get('num_err_log_entries'),'temperature_c':nvme.get('temperature')}
    kernel=subprocess.run(['dmesg','--level=err,crit,alert,emerg'],capture_output=True,text=True)
    errors=[line for line in kernel.stdout.splitlines() if any(d in line or d.removesuffix('n1')+':' in line for d in devices)
            and re.search(r'I/O error|timeout|reset|abort|medium error|critical|failed',line,re.I)]
    zvol=output(['pvesm','path',volume]).strip()
    columns='name,used,available,referenced,volsize,refreservation,usedbyrefreservation,usedbysnapshots'
    datasets=[dict(zip(columns.split(','),row.split('\t'))) for row in output(
        ['zfs','list','-Hp','-o',columns,pool,zvol.removeprefix('/dev/zvol/')]).splitlines()]
    backing['scsi'+str(port)]={'volume':volume,'storage':storage,'zvol':zvol,'datasets':datasets,
        'pool_capacity':output(['zpool','list','-Hp','-o','name,size,allocated,free,capacity,health',pool]).strip(),
        'pool_status':status,'physical_devices':hardware,'smart':smart,'device_sample':sample(devices),
        'pool_io_pressure':io_pressure(),'kernel_storage_errors':len(errors) if not kernel.returncode else None}
print(json.dumps({'guest':guest,'backing':backing}))
'''


def main() -> None:
    """Check the mounted PVC and its known cluster VM without modifying storage."""
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    kubectl=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=12s']
    def get(namespace: str | None, *args: str) -> dict:
        prefix=kubectl+(['-n',namespace] if namespace else [])
        return json.loads(subprocess.check_output(prefix+['get',*args,'-o','json'],text=True,timeout=16))
    pod=get('database','pod','postgres-postgresql-0')
    node=pod['spec']['nodeName']
    if node!='k3s-vm-pumped-piglet-gpu':
        raise SystemExit('PostgreSQL moved. Verify the new host and VM against proxmox/inventory.txt before tracing.')
    claim=next(v['persistentVolumeClaim']['claimName'] for v in pod['spec']['volumes'] if v['name']=='data')
    pvc=get('database','pvc',claim)
    pv=get(None,'pv',pvc['spec']['volumeName'])
    path=(pv['spec'].get('local') or pv['spec'].get('hostPath'))['path']
    data=remote('pumped-piglet',HOST,{'vm':105,'path':path,'guest':GUEST})
    sizes_sql="""SELECT json_build_object(
        'photo_enrichment_bytes',pg_database_size('photo_enrichment'),
        'wal_bytes',(SELECT sum(size) FROM pg_ls_waldir()));"""
    sizes=subprocess.run(kubectl+['-n','database','exec','-i','postgres-postgresql-0','--',
                         'psql','-XqAt','-U','postgres','-d','photo_enrichment','-v','ON_ERROR_STOP=1'],
                         input=sizes_sql,text=True,capture_output=True,timeout=16,check=True)
    print(json.dumps({'node':node,'storage_class':pvc['spec']['storageClassName'],
                      'pvc_capacity':pvc['status']['capacity']['storage'],
                      'database_footprint':json.loads(sizes.stdout),**data},indent=2))


if __name__=='__main__':
    main()
