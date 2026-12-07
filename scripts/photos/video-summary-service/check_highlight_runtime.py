"""Read-only checks for the existing media mount and deployed highlight reader."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess

from provision_k8s import KUB, ssh


def main() -> None:
    """Inspect storage before deployment, or pod resources and cleanup afterward."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vm-mount', action='store_true')
    args = parser.parse_args()
    os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    if args.vm_mount:
        code = """
import json,os,subprocess
from pathlib import Path
path=Path('/mnt/gphotos/library')
mount=json.loads(subprocess.check_output(['findmnt','-J','-T',str(path)]))['filesystems'][0]
os.setgroups([]);os.setgid(10001);os.setuid(10001)
assert path.is_dir() and os.access(path,os.R_OK|os.X_OK)
assert 'ro' in mount['options'].split(',')
print(json.dumps({'mount':mount,'reader_uid':os.getuid(),'library_accessible':True}))
"""
        command = shlex.join(['qm','guest','exec','105','--','python3','-c',code])
        result = json.loads(subprocess.check_output(ssh('pumped-piglet') + [command], text=True))
        if result.get('exitcode') != 0:
            raise RuntimeError('media_mount_preflight_failed')
        print(result['out-data'])
        return
    deployment = json.loads(subprocess.check_output(KUB+['get','deployment/video-summary','-n','video-summary','-o','json']))
    pod_spec = deployment['spec']['template']['spec']
    reader = next(c for c in pod_spec['containers'] if c['name']=='reader')
    vpa = json.loads(subprocess.check_output(KUB+['get','vpa/video-summary','-n','video-summary','-o','json']))
    print(json.dumps({'node_selector':pod_spec.get('nodeSelector'),'resources':reader['resources'],
                      'vpa':vpa['spec']['targetRef'],'image':reader['image']}))
    code = """
import json,os
from pathlib import Path
root=Path('/sys/fs/cgroup')
memory={name:(root/name).read_text().strip() for name in ('memory.current','memory.peak','memory.events') if (root/name).is_file()}
leftovers=list(Path('/tmp').glob('video-highlight-*'))
assert not leftovers
assert Path('/local-3TB-backup/gphotos/library').is_dir()
print(json.dumps({'uid':os.getuid(),'memory':memory,'temporary_exports':len(leftovers),'media_mounted':True}))
"""
    subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],
                   input=code, text=True, check=True)


if __name__ == '__main__':
    main()
