#!/usr/bin/env python3
"""Compile synthetic search intents through existing Bonsai; no media or registry writes."""
import json,os,socket,subprocess,time
from pathlib import Path
from provision_k8s import KUB
from video_summary_service import query_registry as q,native_search

def main():
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    forward=subprocess.Popen(KUB+['port-forward','-n','immich-pilot','svc/photo-bonsai',f'{port}:8080'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.2):break
            except OSError:time.sleep(.1)
        else:raise RuntimeError('port_forward_unavailable')
        os.environ['VIDEO_SUMMARY_BONSAI_URL']=f'http://127.0.0.1:{port}/v1/chat/completions'
        checks=[]
        original_validate=q.validate_definition
        def inspect_synthetic(value):
            try:return original_validate(value)
            except ValueError:
                print(json.dumps({'synthetic_compiler_output':value}),flush=True)
                raise
        q.validate_definition=inspect_synthetic
        cases=[('metadata','Videos whose filename contains EXAMPLE and taken after 2026-01-01T00:00:00Z','supported','immich_metadata'),
               ('visual','Videos showing a dog on a beach','best_effort','immich_smart'),
               ('unsupported','Videos with exactly 37 saved pose observations','not_possible','none'),
               ('partial','Videos whose filename contains EXAMPLE and with exactly 37 saved pose observations','best_effort','immich_metadata')]
        for label,text,status,provider in cases:
            start=time.monotonic()
            try:
                definition,params=q.compile_query(text)
                meaning=False
                if provider=='none':
                    meaning=definition['filter']=={} and params=={} and any('pose' in x.lower() for x in definition['limitations'])
                else:
                    body=native_search.request_body(definition,params,10)
                    expected={'type':{'eq':'VIDEO'},'trashedAt':{'eq':None}}
                    if label in ('metadata','partial'):expected['originalFileName']={'like':'EXAMPLE'}
                    if label=='metadata':expected['takenAt']={'gt':'2026-01-01T00:00:00Z'}
                    meaning=body['filter']==expected
                    if label=='visual':meaning=meaning and all(x in body.get('query','').lower() for x in ('dog','beach'))
                    if label=='partial':meaning=meaning and any('pose' in x.lower() for x in definition['limitations'])
                checks.append({'case':label,'passed':definition['status']==status and definition['provider']==provider and meaning,
                    'meaning_checked':meaning,'compiler_provenance':definition.get('provenance'),
                    'status':definition['status'],'provider':definition['provider'],'params':params,
                    'filter':definition['filter'],'limitations':definition['limitations'],
                    'seconds':round(time.monotonic()-start,2)})
            except Exception as e:checks.append({'case':label,'passed':False,'error_type':type(e).__name__,'reason':str(e) if isinstance(e,q.InvalidQuery) else 'invalid_response'})
            print(json.dumps(checks[-1]),flush=True)
        return 0 if all(x['passed'] for x in checks) else 1
    finally:
        forward.terminate()
        try:forward.wait(timeout=5)
        except subprocess.TimeoutExpired:forward.kill();forward.wait()

if __name__=='__main__':raise SystemExit(main())
