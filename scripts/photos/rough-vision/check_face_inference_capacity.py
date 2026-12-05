"""Inspect Immich's native face backlog and the shared Piglet GPU."""
import json
from pathlib import Path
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
 try{queues[name]={paused:await queue.isPaused(),counts:await queue.getJobCounts()};}
 finally{await queue.close();}
}
console.log(JSON.stringify({queues,job_names:Object.keys(JobName).filter(name=>/face|facial/i.test(name))}));
"""


def main() -> None:
    """Print queue counts and hardware utilization without job payloads."""
    base = ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','immich-pilot']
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
