"""Inspect Immich's native face backlog and the shared Piglet GPU."""
import argparse
import json
from pathlib import Path
import re
import subprocess

READ = r"""
import {createRequire} from 'node:module';
const require=createRequire('/usr/src/app/server/package.json');
const {Queue}=require('bullmq');
const {ConfigRepository}=await import('/usr/src/app/server/dist/repositories/config.repository.js');
const {QueueName,JobName}=await import('/usr/src/app/server/dist/enum.js');
const config=new ConfigRepository().getEnv().bull.config;
const queues={};
for(const [name,value] of Object.entries(QueueName).filter(([key])=>/face|facial/i.test(key))){
 const queue=new Queue(value,{...config,connection:{...config.connection,
   connectTimeout:3000,maxRetriesPerRequest:1,retryStrategy:()=>null}});
 queue.on('error',()=>{});
 try{
  queues[name]={paused:await queue.isPaused(),counts:await queue.getJobCounts()};
  if(name==='FaceDetection'){
   const jobs=await queue.getJobs(['waiting','active','delayed','prioritized'],0,255,true);
   const duplicates=new Map();
   for(const job of jobs){
    if(job.name===JobName.AssetDetectFaces && job.data.id)
     duplicates.set(job.data.id,(duplicates.get(job.data.id)||0)+1);
   }
   queues[name].sampled_jobs=jobs.length;
   queues[name].duplicate_asset_jobs=[...duplicates.values()].reduce((total,count)=>total+count-1,0);
   queues[name].manual_jobs=jobs.filter(job=>String(job.id).startsWith('video-keyframe-detection-v1-')).length;
  }
 }
 finally{await queue.close();}
}
console.log(JSON.stringify({queues,job_names:Object.keys(JobName).filter(name=>/face|facial/i.test(name))}));
"""


def millcores(quantity: str) -> int:
    return int(quantity[:-1]) if quantity.endswith('m') else int(float(quantity)*1000)


def candidate_capacity(base: list[str], node: str) -> dict:
    """Compare scheduler reservations with the existing ML pod's CPU request."""
    payload = json.loads(subprocess.check_output(base+['get','node',node,'-o','json'],text=True,timeout=15))
    detail = subprocess.check_output(base+['describe','node',node],text=True,timeout=15)
    allocated = detail.split('Allocated resources:',1)[1]
    reserved = millcores(re.search(r'^\s+cpu\s+(\S+)',allocated,re.MULTILINE)[1])
    allocatable = millcores(payload['status']['allocatable']['cpu'])
    deployment = json.loads(subprocess.check_output(base+['-n','immich-pilot','get','deployment',
        'immich-machine-learning','-o','json'],text=True,timeout=15))
    containers = deployment['spec']['template']['spec']['containers']
    requested = sum(millcores(c.get('resources',{}).get('requests',{}).get('cpu','0')) for c in containers)
    return {'node':node,'allocatable_millicores':allocatable,'reserved_millicores':reserved,
            'remaining_millicores':allocatable-reserved,'ml_request_millicores':requested,
            'cpu_request_fits':allocatable-reserved>=requested}


def main() -> None:
    """Print queue counts and hardware utilization without job payloads."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate-node', help='Read the candidate node CPU reservation and compare it to Immich ML')
    args = parser.parse_args()
    kubectl = ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig')]
    if args.candidate_node:
        print(json.dumps(candidate_capacity(kubectl,args.candidate_node),indent=2))
        return
    base = kubectl+['-n','immich-pilot']
    queues = subprocess.check_output(base+['exec','-i','deploy/immich-server','--','node',
        '--input-type=module','-'],input=READ,text=True,timeout=25)
    gpu = subprocess.run(base+['exec','deploy/immich-server','--','nvidia-smi',
        '--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu',
        '--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=20)
    logs = subprocess.run(base+['logs','deployment/immich-machine-learning','--since=5m','--tail=500'],
                          capture_output=True,text=True,timeout=20)
    lines = logs.stdout.splitlines()
    signals = {'predict_mentions':sum('/predict' in line for line in lines),
               'cuda_oom_mentions':sum('out of memory' in line.lower() for line in lines),
               'face_model_mentions':sum('face' in line.lower() or 'buffalo' in line.lower() for line in lines)}
    print(json.dumps({**json.loads(queues), 'piglet_shared_gpu':gpu.stdout.strip() if not gpu.returncode else None,
                      'ml_log_signals':signals if not logs.returncode else None},indent=2))


if __name__ == '__main__':
    main()
