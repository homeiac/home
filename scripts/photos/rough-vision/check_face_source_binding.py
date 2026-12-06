"""Diagnose retained manifest membership holds without reading video pixels."""
import json
from query_video_example import BOOT,remote

READ = BOOT + r'''
from pathlib import Path
from source_inputs import native_snapshot
root=Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library/face-backfill/held')
jobs={job['asset']:job for job in native_snapshot()[0]}
out=[]
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 for file in sorted(root.glob('*'),key=lambda f:f.stat().st_mtime,reverse=True)[:12]:
  reason=json.loads(file.read_text()).get('detail')
  if reason!='retained_frame_membership_changed':continue
  job=jobs[file.name]
  manifest=json.loads(Path(job['evidence_manifest']).read_text())['payload']
  recorded=dict(db.execute('SELECT sample,frame_digest FROM household_video_index.frame_data WHERE asset=%s',(file.name,)).fetchall())
  samples={item['id']:item['sha256'] for item in manifest['samples']}
  shared=recorded.keys() & samples.keys()
  out.append({'pg_frames':len(recorded),'manifest_frames':len(samples),'matching_ids':len(shared),
              'matching_digests':sum(recorded[k]==samples[k] for k in shared),
              'pg_only':len(recorded.keys()-samples.keys()),'manifest_only':len(samples.keys()-recorded.keys())})
print(json.dumps(out))
'''

if __name__ == '__main__':
    print(json.dumps(remote('pumped-piglet',READ,{}),indent=2))
