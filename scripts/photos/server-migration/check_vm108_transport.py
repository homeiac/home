"""Read inventoried Proxmox VM108 status and bounded guest-agent response."""
import json
from pathlib import Path
from start_handoff import remote

READ=r'''import json,pathlib,subprocess,time
out={'observed':time.time(),'commands':[]}
for args in (['qm','status','108'],
 ['pvecm','status'],
 ['pvesh','get','/cluster/resources','--type','node','--output-format','json'],
 ['pvesh','get','/cluster/resources','--type','vm','--output-format','json'],
 ['qm','help','resume'],
 ['pvesh','get','/nodes/still-fawn/qemu/108/status/current','--output-format','json'],
 ['journalctl','--no-pager','-n','50','--since','2026-12-03 07:30:00 UTC','--grep','kvm|KVM|internal error|vfio|qemu.*108|108.*qemu'],
 ['qm','guest','exec','108','--timeout','5','--','/usr/bin/python3','-c','import pathlib;print(pathlib.Path("/proc/sys/kernel/random/boot_id").read_text())']):
 start=time.monotonic()
 try:
  p=subprocess.run(args,text=True,capture_output=True,timeout=10)
  out['commands'].append({'argv':args[:6],'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr,'seconds':time.monotonic()-start})
 except subprocess.TimeoutExpired:out['commands'].append({'argv':args[:6],'error':'command_timeout','seconds':time.monotonic()-start})
path=pathlib.Path('/var/log/pve/qemu-server/108.log')
if path.exists():out['qemu_log_tail']=path.read_text(errors='replace')[-10000:]
pidfile=pathlib.Path('/run/qemu-server/108.pid')
if pidfile.exists():
 pid=pidfile.read_text().strip();out['qemu_pid']=pid
 out['qemu_journal']=subprocess.run(['journalctl','--no-pager','-n','40','_PID='+pid],text=True,capture_output=True,timeout=5).stdout
recovery=pathlib.Path('/var/lib/still-fawn-video-recovery')
if recovery.exists():
 out['resume_receipts']=[json.loads(p.read_bytes()) for p in sorted(recovery.glob('resume-*/result.json'),key=lambda p:p.stat().st_mtime)[-2:]]
print(json.dumps(out))'''

if __name__=='__main__':
    result=remote('still-fawn',READ,{})
    Path('/private/tmp/video-vm108-transport.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
