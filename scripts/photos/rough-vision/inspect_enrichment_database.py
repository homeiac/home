"""Read existing video/enrichment keys before changing the finite publish path."""
import argparse,json,sys,time
from pathlib import Path
from general_context import remote
from rollout_io import seal
from rollout_contract import encoded

READ = r'''
import hashlib,json,pathlib,re,subprocess,sys
p=json.load(sys.stdin);sys.path.insert(0,str(pathlib.Path(p['server_script']).parent))
import rollout_store
database,_=rollout_store.native()
with database() as db:
 db.execute('SET TRANSACTION READ ONLY')
 tables=db.execute("SELECT table_schema,table_name,column_name,data_type,is_nullable FROM information_schema.columns WHERE table_schema IN ('household_video_index','household_video_action_evaluation') ORDER BY 1,2,ordinal_position").fetchall()
 constraints=db.execute("SELECT n.nspname,c.relname,k.conname,pg_get_constraintdef(k.oid) FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname IN ('household_video_index','household_video_action_evaluation') ORDER BY 1,2,3").fetchall()
 functions=db.execute("SELECT p.proname,pg_get_functiondef(p.oid) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='household_video_index' AND p.prokind='f'").fetchall()
 units={}
 for unit in ('household-video-index','household-video-rough','household-mmaction-library','household-face-library'):
  text=subprocess.check_output(['systemctl','show',unit,'-p','MainPID','-p','NRestarts','-p','ActiveState','-p','ExecStart'],text=True)
  units[unit]=dict(line.split('=',1) for line in text.splitlines())
 match=re.search(r'(/[^ ;]+/postgres_indexer.py)',units['household-video-index']['ExecStart'])
 implementation={}
 if match:
  path=pathlib.Path(match.group(1)).with_name('pg_index.py');raw=path.read_bytes()
  implementation={'path':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'source':raw.decode()}
 print(json.dumps({'columns':tables,'constraints':constraints,'index_functions':functions,'units':units,'installed_index_writer':implementation}))
'''
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 value=remote('pumped-piglet',READ,json.loads(a.config.read_bytes()))
 seal(a.output,encoded({'observed':time.time(),**value}))
 print(json.dumps({'path':str(a.output),'tables':sorted({r[0]+'.'+r[1] for r in value['columns']})}))
