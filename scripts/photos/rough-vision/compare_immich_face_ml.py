"""Compare native Immich CPU inference without writing face or asset state."""
import argparse
import json
import shlex
import subprocess

from query_video_example import remote  # Loads the repository transport.
from start_handoff import ssh

RUN = r'''
import base64,hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin)
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library/face-backfill/runs')
paths=sorted(root.glob('*/*/*/*/input-binding.json'),key=lambda path:path.stat().st_mtime,reverse=True)
image=None
for path in paths:
 if not (path.parent/'native-faces.json').exists():continue
 receipt=json.loads((path.parent/'native-faces.json').read_text())
 if not receipt.get('faces'):continue
 sample_id=receipt['faces'][0]['sample_id']
 for sample in json.loads(path.read_text())['samples']:
  if sample['id']!=sample_id:continue
  raw=pathlib.Path(sample['file']).read_bytes()
  if hashlib.sha256(raw).hexdigest()!=sample['sha256']:raise ValueError('frame_digest_changed')
  image=base64.b64encode(raw).decode()
  break
 if image:break
if not image:raise ValueError('no_verified_retained_jpeg')
js=r"""
const endpoints={piglet:'http://immich-machine-learning:3003',
                 'still-fawn':'http://immich-machine-learning-still-fawn:3003'};
const input=[];
for await(const chunk of process.stdin)input.push(chunk);
const packet=JSON.parse(input.join(''));
const data=Buffer.from(packet.image,'base64');
const modelName='buffalo_l';
const entries={'facial-recognition':{
 detection:{modelName,options:{minScore:0.7}},recognition:{modelName}
}};
async function predict(site){
 const form=new FormData();
 form.set('entries',JSON.stringify(entries));
 form.set('image',new Blob([data],{type:'image/jpeg'}),'retained.jpg');
 const start=performance.now();
 const response=await fetch(endpoints[site]+'/predict',{method:'POST',body:form,signal:AbortSignal.timeout(85000)});
 if(!response.ok)throw Error(site+' ML HTTP '+response.status);
 const content=await response.json();
 const faces=content['facial-recognition'];
 if(!Array.isArray(faces)||!faces.length)throw Error(site+' response is missing face detections');
 return {site,seconds:(performance.now()-start)/1000,faces:faces.length,
         width:content.imageWidth,height:content.imageHeight};
}
const warm=await Promise.all(Object.keys(endpoints).map(predict));
if(warm[0].faces!==warm[1].faces)throw Error('Different detection counts on identical input');
async function trial(piglet, fawn, concurrency){
 const start=performance.now();
 async function lane(site,total,workers){
  let cursor=0;
  return Promise.all(Array.from({length:Math.min(total,workers)},async()=>{
   while(cursor++<total){
    const item=await predict(site);
    if(item.faces!==warm[0].faces)throw Error('Different detection count under load');
   }
  }));
 }
 await Promise.all([lane('piglet',piglet,concurrency),lane('still-fawn',fawn,1)]);
 const seconds=(performance.now()-start)/1000;
 return {piglet,fawn,concurrency,seconds,per_second:(piglet+fawn)/seconds};
}
const loads=[];
if(packet.load){
 for(const [piglet,fawn,concurrency] of [[16,0,2],[16,0,4],[14,2,4],[12,4,4],[14,2,4],[16,0,4]]){
  loads.push(await trial(piglet,fawn,concurrency));
 }
}
console.log(JSON.stringify({warm,loads,same_face_counts:true}));
"""
node=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
      '-n','immich-pilot','exec','-i','deploy/immich-server','--','node','--input-type=module','-e',js]
job=subprocess.run(node,input=json.dumps({'image':image,'load':p['load']}),capture_output=True,text=True,timeout=105)
if job.returncode:raise ValueError(job.stderr[-1700:])
print(job.stdout)
'''

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--load',action='store_true',help='Run matched bounded detection-and-embedding load trials')
    args=parser.parse_args()
    try:
        command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3','-c',RUN])]
        result = subprocess.run(command,input=json.dumps({'load':args.load}),capture_output=True,text=True,check=True,timeout=115)
        print(json.dumps(json.loads(result.stdout),indent=2))
    except subprocess.TimeoutExpired:
        raise SystemExit('Trial exceeded the transport window. The ML pod may still be warming its model.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'Immich ML trial failed')[-2100:]) from None
