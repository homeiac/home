#!/usr/bin/env python3
"""Save a consumer token for an authorized operator without displaying its value."""
import argparse,base64,json,os,subprocess
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
command=['kubectl','--request-timeout=20s']
if os.environ.get('K3S_API'):command+=['--server='+os.environ['K3S_API']]
result=json.loads(subprocess.check_output(command+['get','secret','video-summary-access','-n','video-summary','-o','json']))
fd=os.open(args.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'wb') as output:output.write(base64.b64decode(result['data']['consumer-token']))
print('Consumer token saved privately')
