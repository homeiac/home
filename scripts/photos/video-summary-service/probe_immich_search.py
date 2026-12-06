#!/usr/bin/env python3
"""Probe native search; explicitly provision asset.read only when authorized.

--provision creates a credential and modifies the private runtime Secret. It is
an operator action requiring authorization, not part of a read-only benchmark.
No credential values, private filenames, asset IDs or response bodies are printed.
"""
import argparse,base64,json,os,time,urllib.request
from pathlib import Path
from provision_k8s import KUB,run
BASE='https://immich.app.home.panderosystems.com/api'


def request(key,path,body=None):
    req=urllib.request.Request(BASE+path,data=json.dumps(body).encode() if body is not None else None,
        headers={'x-api-key':key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=45) as response:return json.load(response)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',type=Path,required=True)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--provision',action='store_true')
    mode.add_argument('--probe-bootstrap',action='store_true',help='Read-only operator probe; never install the bootstrap key')
    parser.add_argument('--bootstrap-secret',choices=['immich-family-viewers','immich-pet-tagger'])
    parser.add_argument('--cases',type=Path)
    args=parser.parse_args()
    os.environ.setdefault('KUBECONFIG',str(Path.home()/'kubeconfig'))
    path=args.state/'immich-search-key.json'
    if args.probe_bootstrap:
        if not args.bootstrap_secret:parser.error('--probe-bootstrap requires --bootstrap-secret')
        secret=json.loads(run(KUB+['get','secret',args.bootstrap_secret,'-n','immich-pilot','-o','json']))['data']
        key=base64.b64decode(secret['api-key']).decode().strip()
    elif path.exists():key=json.loads(path.read_text())['secret']
    else:
        if not args.provision or not args.bootstrap_secret:parser.error('Creating a key requires --provision and an explicitly authorized --bootstrap-secret')
        secret=json.loads(run(KUB+['get','secret',args.bootstrap_secret,'-n','immich-pilot','-o','json']))['data']
        bootstrap=base64.b64decode(secret['api-key']).decode().strip()
        permissions=request(bootstrap,'/api-keys/me')['permissions']
        if 'all' not in permissions and not {'apiKey.create','asset.read'}<=set(permissions):
            raise RuntimeError('authorized_bootstrap_key_lacks_delegation_permissions')
        created=request(bootstrap,'/api-keys',{'name':'video-summary-search-readonly','permissions':['asset.read']})
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as handle:json.dump(created,handle)
        key=created['secret']
    permissions=request(key,'/api-keys/me')['permissions']
    if args.probe_bootstrap:
        if 'asset.read' not in permissions and 'all' not in permissions:raise RuntimeError('bootstrap_cannot_read_assets')
    elif permissions!=['asset.read']:raise RuntimeError('unexpected_runtime_key_permissions')
    if args.provision:
        secret=json.loads(run(KUB+['get','secret','video-summary-access','-n','video-summary','-o','json']))
        encoded=base64.b64encode(key.encode()).decode()
        if secret['data'].get('immich-api-key')!=encoded:
            secret['data']['immich-api-key']=encoded
            run(KUB+['replace','-f','-'],json.dumps(secret))
    checks=[]
    for label,body in [('metadata',{'filter':{'type':{'eq':'VIDEO'},'trashedAt':{'eq':None}},'size':10}),
                       ('smart',{'filter':{'type':{'eq':'VIDEO'},'trashedAt':{'eq':None}},'query':'people walking outdoors','size':10})]:
        start=time.monotonic()
        try:
            result=request(key,'/search/'+label,body)['assets']
            checks.append({'check':label,'seconds':round(time.monotonic()-start,3),'count':len(result['items']),
                'all_video':all(x['type']=='VIDEO' for x in result['items']),'cursor_available':bool(result.get('nextCursor'))})
        except Exception as error:
            checks.append({'check':label,'seconds':round(time.monotonic()-start,3),'passed':False,'error_type':type(error).__name__})
    if args.cases:
        for index,case in enumerate(json.loads(args.cases.read_text()),1):
            start=time.monotonic()
            try:
                result=request(key,'/search/metadata',{'filter':{'type':{'eq':'VIDEO'},'originalFileName':{'eq':case['filename']}},'size':100})
                checks.append({'case':index,'check':'native_filename_membership','seconds':round(time.monotonic()-start,3),
                    'passed':case['asset'] in [x['id'] for x in result['assets']['items']]})
            except Exception as error:
                checks.append({'case':index,'check':'native_filename_membership','passed':False,'error_type':type(error).__name__})
    print(json.dumps({'mode':'operator_read_only' if args.probe_bootstrap else 'dedicated_key',
        'runtime_secret_updated':args.provision,'permissions':permissions,'checks':checks},indent=2))
    if any(item.get('passed') is False or item.get('all_video') is False for item in checks):
        raise SystemExit(1)


if __name__=='__main__':main()
