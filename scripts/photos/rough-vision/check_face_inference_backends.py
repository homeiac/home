"""Read live Immich face settings and inference hosts without exposing credentials."""
import argparse
import json
from pathlib import Path
import subprocess

READ = r"""
import fs from 'node:fs/promises';
const path=process.env.IMMICH_CONFIG_FILE;
const raw=path?await fs.readFile(path,'utf8'):'';
import {createRequire} from 'node:module';
const require=createRequire('/usr/src/app/server/package.json');
let parsedBy=null, config={};
for (const library of ['yaml','js-yaml']){
 try {const parser=require(library);config=(parser.parse||parser.load)(raw);parsedBy=library;break;}
 catch{}
}
const ml=config?.machineLearning||{};
function hosts(urls){
 return [...new Set(urls.flatMap(v=>{try{return [new URL(v).hostname];}catch{return [];}}))];
}
const configured=Array.isArray(ml.urls)?ml.urls:[];
const fallback=[(process.env.IMMICH_MACHINE_LEARNING_URL||'').trim()].filter(Boolean);
const health=await Promise.all((configured.length?configured:fallback).map(async value=>{
 try{
  const url=new URL(value);
  url.username='';url.password='';url.pathname='/ping';url.search='';url.hash='';
  return {host:url.hostname,status:(await fetch(url,{signal:AbortSignal.timeout(5000)})).status};
 }catch{return {status:null};}
}));
console.log(JSON.stringify({parsed_by:parsedBy,enabled:ml.enabled??null,face_enabled:ml.facialRecognition?.enabled??null,
 configured_hosts:hosts(configured),fallback_hosts:hosts(fallback),health}));
"""


def main() -> None:
    """Report live routing and local deployment availability."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-fleet',action='store_true',
                        help='Require the configured internal route and both ready inference nodes')
    args = parser.parse_args()
    base = ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','immich-pilot']
    result = subprocess.check_output(base+['exec','-i','deploy/immich-server','--',
        'node','--input-type=module','-'],input=READ,text=True,timeout=25)
    config = json.loads(result)
    result = subprocess.check_output(base+['get','deployment','immich-machine-learning','-o','json'],
                                     text=True,timeout=20)
    deployment = json.loads(result)
    template = deployment['spec']['template']['spec']
    config['inference_image'] = template['containers'][0]['image']
    config['inference_node'] = template.get('nodeSelector',{}).get('kubernetes.io/hostname')
    config['in_cluster_ml_replicas'] = deployment['spec']['replicas']
    config['in_cluster_ml_ready'] = deployment.get('status',{}).get('readyReplicas',0)
    if args.require_fleet:
        route = 'immich-face-ml-fleet'
        endpoints = subprocess.check_output(base+['get','endpointslice','-l',
            'kubernetes.io/service-name='+route,'-o','json'],text=True,timeout=20)
        nodes = {endpoint['nodeName'] for item in json.loads(endpoints)['items']
                 for endpoint in item['endpoints']
                 if endpoint['conditions'].get('ready') is True}
        config['production_ready_nodes'] = sorted(nodes)
    print(json.dumps(config,indent=2))
    if args.require_fleet and (config['configured_hosts'] != [route] or
        not any(h.get('host')==route and h['status']==200 for h in config['health']) or
        nodes!={'k3s-vm-pumped-piglet-gpu','k3s-vm-still-fawn'}):
        raise SystemExit('Immich ML fleet is not yet ready on both nodes.')


if __name__ == '__main__':
    main()
