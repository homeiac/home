"""Compare native Immich CPU inference without writing face or asset state."""
import json
import shlex
import subprocess

from query_video_example import remote  # Loads the repository transport.
from start_handoff import ssh

RUN = r'''
import base64,hashlib,json,pathlib,subprocess,sys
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
const data=Buffer.from(input.join(''),'base64');
const entries={'facial-recognition':{detection:{modelName:'buffalo_l',options:{minScore:0.7}}}};
async function predict(site){
 const form=new FormData();
 form.set('entries',JSON.stringify(entries));
 form.set('image',new Blob([data],{type:'image/jpeg'}),'retained.jpg');
 const start=performance.now();
 const response=await fetch(endpoints[site]+'/predict',{method:'POST',body:form,signal:AbortSignal.timeout(85000)});
 if(!response.ok)throw Error(site+' ML HTTP '+response.status);
 const content=await response.json();
 const value=content['facial-recognition']?.detection||content['facial-recognition'];
 if(!Array.isArray(value?.boxes)||!value.boxes.length)throw Error(site+' response is missing face boxes');
 return {site,seconds:(performance.now()-start)/1000,faces:value.boxes.length,
         width:content.imageWidth,height:content.imageHeight};
}
const cold=await Promise.all(Object.keys(endpoints).map(predict));
const warm=[];
for(let run=0;run<3;run++)warm.push(await Promise.all(Object.keys(endpoints).map(predict)));
if(warm.some(pair=>pair[0].faces!==pair[1].faces))throw Error('Different detection counts on identical input');
console.log(JSON.stringify({cold,warm,same_face_counts:true}));
"""
node=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
      '-n','immich-pilot','exec','-i','deploy/immich-server','--','node','--input-type=module','-e',js]
job=subprocess.run(node,input=image,capture_output=True,text=True,timeout=105)
if job.returncode:raise ValueError(job.stderr[-1700:])
print(job.stdout)
'''

if __name__ == '__main__':
    try:
        command = ssh('pumped-piglet') + [shlex.join(['/usr/bin/python3','-c',RUN])]
        result = subprocess.run(command,input='{}',capture_output=True,text=True,check=True,timeout=115)
        print(json.dumps(json.loads(result.stdout),indent=2))
    except subprocess.TimeoutExpired:
        raise SystemExit('Trial exceeded the transport window. The ML pod may still be warming its model.') from None
    except subprocess.CalledProcessError as error:
        raise SystemExit((error.stderr or 'Immich ML trial failed')[-2100:]) from None
