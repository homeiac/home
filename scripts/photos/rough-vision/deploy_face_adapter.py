"""Deploy only the frame importer in a new immutable face-service revision.

Preserves the inactive service state and backs up the unit. Refuses to interrupt
a running face service; source evidence and all other worker code are preserved.
"""
import json
from pathlib import Path
from query_video_example import remote

INSTALL=r'''
import hashlib,json,pathlib,re,subprocess,sys
p=json.load(sys.stdin);unit='household-mmaction-faces.service'
state=subprocess.check_output(['systemctl','show',unit,'-p','ActiveState','--value'],text=True).strip()
if state not in ('inactive','failed'):raise ValueError('face_service_must_be_idle_and_stopped')
unit_path=pathlib.Path('/etc/systemd/system')/unit;old=unit_path.read_text()
match=re.search(r'ExecStart=/usr/bin/python3 (\S+)/face_library.py ',old)
if not match:raise ValueError('unrecognized_face_service')
source=pathlib.Path(match[1]);files={str(f.relative_to(source)):f.read_bytes() for f in source.rglob('*') if f.is_file() and '__pycache__' not in f.parts and f.name!='previous-unit.txt'}
files['cricket/immich_frames.py']=p['source'].encode();compile(p['source'],'immich_frames.py','exec')
revision=hashlib.sha256(json.dumps({n:hashlib.sha256(b).hexdigest() for n,b in files.items()},sort_keys=True).encode()).hexdigest()
target=source.parent/('face-eligibility-'+revision)
for name,data in files.items():
 path=target/name;path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists() and path.read_bytes()!=data:raise ValueError('immutable_conflict')
 if not path.exists():path.write_bytes(data)
backup=target/'previous-unit.txt'
if source!=target:
 if not backup.exists():backup.write_text(old)
 temporary=unit_path.with_suffix('.staged');temporary.write_text(old.replace(str(source)+'/face_library.py',str(target)+'/face_library.py'))
 temporary.replace(unit_path);subprocess.run(['systemctl','daemon-reload'],check=True)
actual=subprocess.check_output(['systemctl','show',unit,'-p','ExecStart','-p','ActiveState'],text=True)
if str(target)+'/face_library.py' not in actual:raise ValueError('unit_readback')
print(json.dumps({'revision':revision,'code':str(target),'state':state,'unit':unit,'backup':str(backup),'started':False}))
'''
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();source=Path(__file__).resolve().parents[2]/'knowledge-index/cricket/immich_frames.py'
    value=remote('pumped-piglet',INSTALL,{'source':source.read_text()})
    args.output.parent.mkdir(parents=True,exist_ok=True);args.output.write_text(json.dumps(value,indent=2))
    print(json.dumps(value))
