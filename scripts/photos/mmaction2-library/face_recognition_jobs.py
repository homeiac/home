"""Submit missing face stages to Immich's native queues."""
import json
import subprocess
from collections.abc import Callable
from uuid import UUID

BRIDGE = r"""
import {createRequire} from 'node:module';
const require=createRequire('/usr/src/app/server/package.json');
const {Queue}=require('bullmq');
const {ConfigRepository}=await import('/usr/src/app/server/dist/repositories/config.repository.js');
const {QueueName,JobName}=await import('/usr/src/app/server/dist/enum.js');
const config=new ConfigRepository().getEnv().bull.config;
const queue=new Queue(stage==='recognition'?QueueName.FacialRecognition:QueueName.FaceDetection,{...config,
 connection:{...config.connection,connectTimeout:3000,maxRetriesPerRequest:1,retryStrategy:()=>null}});
queue.on('error',()=>{});
try {
 const states={};
 const waiting=stage==='detection'?await queue.getJobs(['waiting','active','delayed','prioritized'],0,255,true):[];
 const wanted=new Set(ids);
 const inFlight=new Map(waiting
   .filter(job=>job.name===JobName.AssetDetectFaces&&wanted.has(job.data.id))
   .map(job=>[job.data.id,job]));
 for(const id of ids){
  const recognition=stage==='recognition';
  if(inFlight.has(id)){
   states[id]=await inFlight.get(id).getState();
   continue;
  }
  if(!recognition && waiting.length>=256){
   states[id]='queue_sample_incomplete';
   continue;
  }
  const key=(recognition?'video-keyframe-v1-':'video-keyframe-detection-v1-')+id;
  const job=(await queue.getJob(key)) || await queue.add(
   recognition?JobName.FacialRecognition:JobName.AssetDetectFaces,
   recognition?{id,deferred:false}:{id,force:false},{jobId:key,removeOnComplete:false,removeOnFail:false,attempts:3,backoff:{type:'exponential',delay:5000}});
  let state=await job.getState();
  // Detection callers have just verified the asset still lacks its native marker.
  // Retry the same terminal job after backend recovery, with bounded attempts.
  if(!recognition && ['completed','failed'].includes(state) && job.finishedOn &&
     Date.now()-job.finishedOn>=60000 && (job.attemptsStarted||0)<4){
   await job.retry(state);
   state=await job.getState();
  }
  states[id]=state;
 }
 console.log(JSON.stringify(states));
} finally {await queue.close();}
"""


def run_jobs(ids: list[str], kubectl: Callable[[str], list[str]], stage: str) -> dict:
    """Read native job state and retry a bounded detection with missing output."""
    if not ids:
        return {'complete': True, 'jobs': {}}
    if stage not in ('recognition','detection'):
        raise ValueError('unsupported_face_queue_stage')
    assets = [str(UUID(value)) for value in ids]
    result = subprocess.run(
        kubectl('immich-server') + ['node', '--input-type=module', '-'],
        input='const ids=' + json.dumps(assets) + ';const stage=' + json.dumps(stage) + ';\n' + BRIDGE,
        capture_output=True, text=True, check=True, timeout=45,
    )
    jobs = json.loads(result.stdout)
    if set(jobs) != set(assets):
        raise ValueError('face_job_readback_mismatch')
    return {'complete': all(state == 'completed' for state in jobs.values()), 'jobs': jobs}
