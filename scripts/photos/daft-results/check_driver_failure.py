"""Read the prior driver crash with connection strings removed from output."""
import os
from pathlib import Path
import re
import subprocess
import argparse
from check_api import kubectl_command

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--follow',action='store_true');args=parser.parse_args()
    try:
        p=subprocess.run(kubectl_command()+['--request-timeout=20s','-n','claudecodeui','logs',
            'deployment/household-video-daft-video-driver','-c','driver','--follow' if args.follow else '--previous','--tail=60'],
            env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')},capture_output=True,text=True,timeout=25)
        value=p.stdout+'\n'+p.stderr
    except subprocess.TimeoutExpired as error:
        value=(error.stdout or b'').decode(errors='replace')+'\n'+(error.stderr or b'').decode(errors='replace')
    value=re.sub(r'postgres(?:ql)?://[^\s\"\'<>]+','<database connection>',value)
    value=re.sub(r'(?i)(password\s*=\s*)[^\s,;]+',r'\1<redacted>',value)
    print(value)
