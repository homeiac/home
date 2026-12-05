"""Submit missing detections to the existing Immich FacialRecognition queue."""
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
const queue=new Queue(QueueName.FacialRecognition,{...config,
 connection:{...config.connection,connectTimeout:3000,maxRetriesPerRequest:1,retryStrategy:()=>null}});
queue.on('error',()=>{});
try {
 const states={};
 for(const id of ids){
  const key='video-keyframe-v1-'+id;
  const job=(await queue.getJob(key)) || await queue.add(JobName.FacialRecognition,
   {id,deferred:false},{jobId:key,removeOnComplete:false,removeOnFail:false,attempts:3,backoff:{type:'exponential',delay:5000}});
  states[id]=await job.getState();
 }
 console.log(JSON.stringify(states));
} finally {await queue.close();}
"""


def recognize(ids: list[str], kubectl: Callable[[str], list[str]]) -> dict:
    """Save terminal native job evidence, including faces left without a person."""
    if not ids:
        return {'complete': True, 'jobs': {}}
    faces = [str(UUID(face)) for face in ids]
    result = subprocess.run(
        kubectl('immich-server') + ['node', '--input-type=module', '-'],
        input='const ids=' + json.dumps(faces) + ';\n' + BRIDGE,
        capture_output=True, text=True, check=True, timeout=45,
    )
    jobs = json.loads(result.stdout)
    if set(jobs) != set(faces):
        raise ValueError('recognition_job_readback_mismatch')
    return {'complete': all(state == 'completed' for state in jobs.values()), 'jobs': jobs}
