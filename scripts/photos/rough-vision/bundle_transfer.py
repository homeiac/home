"""Reuse the qualified review-bundle immutable transfer protocol."""
SAVE=r'''
import base64,hashlib,json,os,pathlib,sys,tempfile
p=json.load(sys.stdin)
if len(p['digest'])!=64 or any(x not in '0123456789abcdef' for x in p['digest']):raise ValueError('digest')
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/qualification/reviews')/p['digest'];root.mkdir(parents=True,exist_ok=True)
def seal(path,raw):
 if path.exists():
  if path.is_symlink() or path.read_bytes()!=raw:raise ValueError('immutable_conflict')
 else:
  fd,tmp=tempfile.mkstemp(prefix='.prepare-',dir=root)
  try:
   with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
   try:os.link(tmp,path)
   except FileExistsError:
    if path.is_symlink() or path.read_bytes()!=raw:raise ValueError('immutable_race')
  finally:os.unlink(tmp)
 fd=os.open(root,os.O_DIRECTORY)
 try:os.fsync(fd)
 finally:os.close(fd)
 return hashlib.sha256(path.read_bytes()).hexdigest()
saved={}
for item in p.get('files',[]):
 if pathlib.Path(item['name']).name!=item['name']:raise ValueError('basename')
 raw=base64.b64decode(item['data'],validate=True)
 if hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('transfer_digest')
 saved[item['name']]=seal(root/item['name'],raw)
if p.get('manifest'):
 raw=json.dumps(p['manifest'],sort_keys=True,allow_nan=False).encode()
 if hashlib.sha256(raw).hexdigest()!=p['digest']:raise ValueError('manifest_digest')
 for name,pin in p['manifest']['files'].items():
  if pathlib.Path(name).name!=name or hashlib.sha256((root/name).read_bytes()).hexdigest()!=pin:raise ValueError('readback_digest')
 saved['manifest.json']=seal(root/'manifest.json',raw)
print(json.dumps({'root':str(root),'readback':saved,'manifest_verified':bool(p.get('manifest'))}))
'''
