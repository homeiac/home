"""Profile one existing accepted entry against a private queue copy on Piglet.

Never changes canonical queue, index pointers, claims, or worker services. This
measures index processing only; source access is bound to the copied native row.
"""
import json
import sys
from pathlib import Path
from start_handoff import remote

CODE=r'''import collections,importlib.util,json,pathlib,re,shlex,sqlite3,subprocess,sys,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1')
command=subprocess.check_output(['systemctl','show','household-video-index','-p','ExecStart','--value'],text=True)
environment=shlex.split(subprocess.check_output(['systemctl','show','household-video-index','-p','Environment','--value'],text=True))
import os
for value in environment:
 if value.startswith(('PYTHONPATH=','VIDEO_INDEX_LIBRARY=')):
  name,_,val=value.partition('=');os.environ[name]=val
  if name=='PYTHONPATH':sys.path[:0]=val.split(':')
script=pathlib.Path(re.search(r'(/[^ ;]+/indexer.py)',command).group(1));spec=importlib.util.spec_from_file_location('selected_indexer',script);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
owner,index=module.load_owner();canonical=owner.context['queue'].path.parent
candidate=pathlib.Path(__file__).with_name('candidate.py')
if candidate.exists():
 spec=importlib.util.spec_from_file_location('cricket._profile_candidate',candidate);index=importlib.util.module_from_spec(spec);spec.loader.exec_module(index)
root=s/'diagnostics'/'index-cost'/str(time.time_ns());root.mkdir(parents=True,mode=0o700)
try:
 seed=pathlib.Path(__file__).with_name('seed.json');seed=json.loads(seed.read_bytes()) if seed.exists() else None
 source=(pathlib.Path(seed['private_root']) if seed else canonical)/'queue.sqlite3'
 with sqlite3.connect(source.as_uri()+'?mode=ro',uri=True) as src,sqlite3.connect(root/'queue.sqlite3') as dst:src.backup(dst)
 with sqlite3.connect(root/'queue.sqlite3') as db:
  if seed:
   parent=db.execute('SELECT parent FROM temporal_index_revisions WHERE revision=?',(seed['result']['revision'],)).fetchone()[0]
   db.execute('UPDATE temporal_index_head SET revision=?',(parent,));db.execute("UPDATE temporal_index_outbox SET state='pending',revision=NULL WHERE event=?",(seed['result']['event'],))
  parent=index.head(db);versions=dict(db.execute('SELECT asset,source_version FROM jobs'))
 base=index.resolve_revision(root)
 (root/'projection-current').symlink_to(base)
 for name in index.FILES:(root/name).symlink_to('projection-current/'+name)
 phases=collections.defaultdict(float);stack=[]
 def timed(name,fn):
  def call(*args,**kwargs):
   begin=time.perf_counter();child=[0.0];stack.append(child)
   try:return fn(*args,**kwargs)
   finally:
    elapsed=time.perf_counter()-begin;stack.pop();phases[name]+=elapsed-child[0]
    if stack:stack[-1][0]+=elapsed
  return call
 for name in ('validate_descriptor','verify_revision','append_delta','digest','seal','expose'):
  setattr(index,name,timed(name,getattr(index,name)))
 started=time.time()
 with index.owner(root):result=timed('selection_commit_other',index.apply_one)(root,lambda asset:versions[asset],querier=timed('query',index.query))
 out={'observed':time.time(),'started':started,'seconds':time.time()-started,'phases':dict(phases),'result':result,'private_root':str(root),'canonical_writes':False,'source_access_measured':False}
 if candidate.exists():
  target=index.resolve_revision(root)
  full=index.query(target/'temporal.sqlite3',1.5);actual=json.loads((target/'query.json').read_bytes())
  if actual!=full:raise ValueError('incremental_full_query_mismatch')
  index.verify_revision(root,result['revision'])
  out['full_query_equal']=True;out['revision_verified']=True
 (root/'profile.json').write_text(json.dumps(out));print(json.dumps(out))
finally:owner.close()
'''

if __name__=='__main__':
    # A finite server job outlives this invocation; no Mac-dependent processing.
    from start_handoff import INSTALL
    import hashlib
    files={'profile_index.py':CODE}
    if '--candidate' in sys.argv:
        source=Path('/private/tmp/video-index-cost/candidate.py').read_text()
        seed=json.loads(Path('/private/tmp/video-index-baseline.json').read_bytes())
        # INSTALL only accepts Python source; embed the nonsecret private seed as
        # a literal in the profiling source rather than treating it as a module.
        files['profile_index.py']=CODE.replace("seed=pathlib.Path(__file__).with_name('seed.json');seed=json.loads(seed.read_bytes()) if seed.exists() else None",'seed='+repr(seed))
        files['candidate.py']=source
        files['temporal_index.py']=Path('/private/tmp/video-index-cost/temporal_index.py').read_text()
    pin=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
    installed=remote('pumped-piglet',INSTALL,{'bundle':pin,'files':files})
    launch=r'''import json,pathlib,subprocess,sys
p=json.load(sys.stdin);log=pathlib.Path('/var/lib/household-video/coordinator-v1/diagnostics/index-profile-'+p['pin']+'.log');log.parent.mkdir(exist_ok=True)
unit='household-video-index-profile-'+p['pin'][:12]
subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=StandardOutput=append:'+str(log),'--property=StandardError=append:'+str(log),'/usr/bin/python3',p['script']],check=True)
print(json.dumps({'unit':unit,'log':str(log)}))'''
    result=remote('pumped-piglet',launch,{'pin':pin,'script':installed['profile_index.py']})
    Path('/private/tmp/video-index-profile-start.json').write_text(json.dumps(result));print(json.dumps(result))
