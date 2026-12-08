"""Inspect and optionally retry stale native Immich work for held video frames."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server-migration'))
from start_handoff import remote


JOBS = r"""
import {createRequire} from 'node:module';
const require=createRequire('/usr/src/app/server/package.json');
const {Queue}=require('bullmq');
const {ConfigRepository}=await import('/usr/src/app/server/dist/repositories/config.repository.js');
const {QueueName,JobName}=await import('/usr/src/app/server/dist/enum.js');
const config=new ConfigRepository().getEnv().bull.config;
const detection=new Queue(QueueName.FaceDetection,config);
const thumbnails=new Queue(QueueName.ThumbnailGeneration,config);
const counts={missing_previews:0,stale_detections:0,retried:0,previews_queued:0};
try {
  for(const [id,hasPreview] of candidates){
    const job=await detection.getJob('video-keyframe-detection-v1-'+id);
    if(!job || job.name!==JobName.AssetDetectFaces || job.data.id!==id ||
       job.attemptsStarted!==4 || !job.finishedOn ||
       await job.getState()!=='completed') continue;
    const key='video-keyframe-preview-recovery-v1-'+id;
    const previewJob=await thumbnails.getJob(key);
    if(hasPreview && Date.now()-job.finishedOn<86400e3 &&
       !(previewJob && await previewJob.getState()==='completed')) continue;
    if(!hasPreview) counts.missing_previews++;
    else counts.stale_detections++;
    if(!options.apply || counts.retried+counts.previews_queued>=options.limit) continue;
    if(hasPreview){
      await job.retry('completed');
      counts.retried++;
    }else{
      if(!previewJob){
        await thumbnails.add(JobName.AssetGenerateThumbnails,{id},{jobId:key,attempts:1,
          removeOnComplete:false,removeOnFail:false});
        counts.previews_queued++;
      }
    }
  }
  console.log(JSON.stringify(counts));
}finally{await detection.close();await thumbnails.close();}
"""


READ = r'''
import hashlib,json,os,pathlib,re,subprocess,sys,time
from uuid import UUID
options=json.load(sys.stdin)
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library/face-backfill')
service=subprocess.check_output(['systemctl','show','household-video-face-backfill.service','-p','ExecStart','--value'],text=True)
sys.path.insert(0,re.search(r'/usr/bin/python3 (\S+)/face_backfill.py ',service)[1])
from source_inputs import database
ids=set()
holds=[]
with database() as db:
    db.execute('SET TRANSACTION READ ONLY')
    for marker in sorted((root/'held').iterdir()):
        try:
            original=marker.stat()
            hold=json.loads(marker.read_bytes())
            if hold['state']!='native_jobs_pending_or_failed':
                continue
            paths=(root/'runs'/marker.name).glob('*/*/*/progress.json')
            recent=[path for path in paths if 0<=original.st_mtime-path.stat().st_mtime<=120]
            progress_path=max(recent,key=lambda path:path.stat().st_mtime,default=None)
            if progress_path is None:
                continue
            evidence=json.loads(progress_path.with_name('input-binding.json').read_bytes())
            progress=json.loads(progress_path.read_bytes())
            asset=evidence['asset']
            if marker.name!=asset['id']:
                continue
            receipt=json.loads(progress_path.with_name('packet.json').read_bytes())['input_receipt']
            raw=(pathlib.Path(receipt['directory'])/'input.json').read_bytes()
            if hashlib.sha256(raw).hexdigest()!=evidence['source_input_sha256']:
                continue
            spec=json.loads(raw)
        except (OSError,ValueError,KeyError):
            continue
        if not db.execute("""SELECT 1 FROM household_video_index.partition_data p
                JOIN household_video_index.provenance_data v USING(asset)
                WHERE p.asset=%s AND p.source_version=%s AND v.binding_digest=%s""",
                (marker.name,spec['source_sha256'],spec['binding_digest'])).fetchone():
            continue
        batch={str(UUID(value)) for value in (progress.get('detection') or {}).get('jobs',{})}
        ids.update(batch)
        if (batch and len(batch)==progress.get('pending') and 'retry_at' not in hold
                and not progress_path.with_name('parallel-slice.json').exists()):
            holds.append((marker,original,batch))
if not ids:
    print(json.dumps({'candidates':0}))
    raise SystemExit()
sql="""BEGIN READ ONLY;
SELECT json_agg(json_build_array(a.id,j."facesRecognizedAt" IS NOT NULL,
  EXISTS(SELECT FROM asset_file f WHERE f."assetId"=a.id AND f.type='preview')))
FROM asset a JOIN asset_job_status j ON j."assetId"=a.id
WHERE a.visibility='timeline' AND a.type='IMAGE' AND a."deletedAt" IS NULL
 AND a."originalFileName" LIKE 'cricket-frame-%.jpg'
 AND a.id IN ("""+','.join("'"+asset+"'" for asset in sorted(ids))+');'
kube=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
      '-n','immich-pilot','exec','-i']
rows=subprocess.run(kube+['deploy/immich-postgres','--','psql','-qXAt','-v','ON_ERROR_STOP=1',
                    '-U','immich','-d','immich','-c',sql],capture_output=True,text=True,timeout=12,check=True)
readback=json.loads(rows.stdout) or []
candidates=[(asset,preview) for asset,detected,preview in readback if not detected]
detected={asset for asset,complete,_ in readback if complete}
woken=ready=0
for marker,original,batch in holds:
    if not batch<=detected:
        continue
    ready+=1
    if options['apply']:
        try:
            current=marker.stat()
            if (current.st_ino,current.st_mtime_ns)==(original.st_ino,original.st_mtime_ns):
                os.utime(marker,ns=(current.st_atime_ns,int((time.time()-901)*1e9)))
                woken+=1
        except FileNotFoundError:
            pass
options_for_node={key:options[key] for key in ('apply','limit')}
program=f'const candidates={json.dumps(candidates)}; const options={json.dumps(options_for_node)};\n'+options['jobs']
result=subprocess.run(kube+['deploy/immich-server','--','node','--input-type=module','-'],
                      input=program,capture_output=True,text=True,timeout=16,check=True)
print(json.dumps({'candidates':len(candidates),'native_ready_holds':ready,'holds_woken':woken,
                  **json.loads(result.stdout)}))
'''


def main() -> None:
    """Print aggregate results, using read-only inspection by default."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--limit', type=int, choices=range(1, 13), default=12)
    args = parser.parse_args()
    print(remote('pumped-piglet', READ, {'jobs':JOBS, 'apply':args.apply, 'limit':args.limit}))


if __name__ == '__main__':
    main()
