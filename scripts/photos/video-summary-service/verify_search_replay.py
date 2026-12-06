#!/usr/bin/env python3
"""Verify real registered metadata replay with the compiler forbidden in the pod."""
import argparse,json,os,subprocess
from pathlib import Path
from provision_k8s import KUB
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cases',type=Path,required=True);a=p.parse_args()
os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
cases=json.loads(a.cases.read_text())[:2]
code='cases='+repr(cases)+'\n'+r'''
import json,urllib.request,os
from unittest.mock import patch
from video_summary_service import query_registry as q
original=urllib.request.urlopen
calls=[]
def metadata_only(request,*args,**kwargs):
 if request.full_url!=os.environ['VIDEO_SUMMARY_IMMICH_API_URL'].rstrip('/')+'/search/metadata':
  raise AssertionError('non_metadata_http_forbidden')
 calls.append('metadata')
 return original(request,*args,**kwargs)
with patch.object(q,'compile_query',side_effect=AssertionError('compiler_forbidden')) as compiler,patch.object(urllib.request,'urlopen',side_effect=metadata_only):
 saved=q.register('Videos whose filename equals '+json.dumps(cases[0]['filename']))
 definition=q.get_definition(saved['query_id'],saved['revision'])
 one=q.execute(definition,saved['params'],100)
 changed={name:cases[1]['filename'] for name in saved['params']}
 two=q.execute(definition,changed,100)
 passed=saved['reused'] and all(case['asset'] in [r['asset'] for r in result['results']] for case,result in zip(cases,[one,two]))
 passed=passed and compiler.call_count==0 and calls==['metadata','metadata']
 print(json.dumps({'passed':passed,'compiler_calls':compiler.call_count,'native_metadata_calls':len(calls),'changed_parameter_membership':passed},indent=2))
 raise SystemExit(0 if passed else 1)
'''
subprocess.run(KUB+['exec','-i','-n','video-summary','deploy/video-summary','-c','reader','--','python','-'],input=code,text=True,check=True)
