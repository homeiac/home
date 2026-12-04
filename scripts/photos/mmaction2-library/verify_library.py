"""Read durable library counts, live services, runtime archive and protected GPU use."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

READ = r'''import json,pathlib,subprocess,sys,time
p=json.load(sys.stdin);root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/library')
unit=subprocess.check_output(['systemctl','show','household-mmaction-library','-p','ExecStart'],text=True)
import re
match=re.search(r'/usr/bin/python3 (\S+)/library.py',unit)
if not match:raise ValueError('installed_code_path')
sys.path.insert(0,match[1]);from source_inputs import database
out={'observed':time.time(),'code':match[1]}
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 if db.execute("SELECT to_regclass('household_video_action_sources')").fetchone()[0]:
  out['states']=dict(db.execute('SELECT status,count(*) FROM household_video_action_sources GROUP BY status').fetchall())
  out['current']=db.execute('SELECT count(*),count(DISTINCT asset) FROM household_video_current_actions').fetchone()
  out['recent']=db.execute('SELECT asset,status,reason FROM household_video_action_sources ORDER BY updated_at DESC LIMIT 4').fetchall()
  if p.get('start_faces'):subprocess.run(['systemctl','start','household-mmaction-faces.service'],check=True)
out['services']=subprocess.run(['systemctl','show','household-mmaction-library.service','household-mmaction-metrics.service','household-mmaction-faces.service','-p','Id','-p','ActiveState','-p','SubState','-p','ExecMainStatus'],capture_output=True,text=True).stdout
for name in ('bootstrap.log','library.log','faces.log','metrics.json','metrics-error.json','active.json'):
 f=root/name
 if f.exists():out[name]=json.loads(f.read_bytes()) if name.endswith('.json') else f.read_text()[-2000:]
archive=root.parent/'standalone-runtime'
out['archive']={f.name:f.stat().st_size for f in archive.glob('*') if f.is_file()}
active=out.get('active.json',{})
if active.get('run'):
 for name in ('progress.json','result.json','error.json'):
  f=pathlib.Path(active['run'])/name
  if f.exists():out['active_'+name]=json.loads(f.read_bytes())
print(json.dumps(out))'''

if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--start-faces', action='store_true'); args = parser.parse_args()
    result = remote('pumped-piglet', READ, {'start_faces': args.start_faces})
    Path('/private/tmp/mmaction2-evidence/library-readback.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
