#!/usr/bin/env python3
"""Exercise real pod readers with model/HTTP/host-command clients forbidden."""
import argparse,json,os,subprocess
from pathlib import Path
from provision_k8s import KUB
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cases',type=Path,required=True);args=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
asset=json.loads(args.cases.read_text())[0]['asset']
code='asset='+repr(asset)+'\n'+r'''
import json,urllib.request,subprocess
from unittest.mock import patch
from urllib.parse import urlencode
from video_summary_service import api,query_registry,native_search
checks=[]
with patch.object(query_registry,'compile_query',side_effect=AssertionError('model_forbidden')) as compiler, \
     patch.object(native_search,'search',side_effect=AssertionError('native_search_forbidden')) as native, \
     patch.object(urllib.request,'urlopen',side_effect=AssertionError('http_forbidden')) as http, \
     patch.object(subprocess,'run',side_effect=AssertionError('host_command_forbidden')) as command, \
     patch.object(subprocess,'check_output',side_effect=AssertionError('host_command_forbidden')) as output:
 for label,target in [('video','/v1/videos?'+urlencode({'video':asset})),
                      ('catalog','/v1/catalog'),
                      ('photos','/v1/photos?profile=general-gps-backfill-947c0ed75e1e63ecdc5c')]:
  try:
   status,body=api.dispatch(target)
   checks.append({'endpoint':label,'passed':status==200,'count':len(body.get('results',[]))})
  except Exception as error:checks.append({'endpoint':label,'passed':False,'error_type':type(error).__name__})
 calls={'compiler':compiler.call_count,'native_search':native.call_count,'http':http.call_count,
        'host_commands':command.call_count+output.call_count}
passed=all(x['passed'] for x in checks) and not any(calls.values())
print(json.dumps({'passed':passed,'checks':checks,'forbidden_calls':calls},indent=2))
raise SystemExit(0 if passed else 1)
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
