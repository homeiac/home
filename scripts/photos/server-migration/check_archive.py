"""Inventory held index dependencies without changing any canonical state."""
import hashlib
import json
from pathlib import Path
from start_handoff import remote

CODE=r'''import json,pathlib,sqlite3,time
s=pathlib.Path('/var/lib/household-video/coordinator-v1');runtime=pathlib.Path(json.loads((s/'relocation/source-closed.json').read_bytes())['runtime'])
with sqlite3.connect((runtime/'queue.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
 rows=[dict(zip(('event','descriptor','sha256'),r)) for r in db.execute("SELECT event,descriptor,descriptor_sha256 FROM temporal_index_outbox WHERE state='held'")]
 reasons=db.execute('SELECT reason,count(*) FROM temporal_index_holds GROUP BY reason').fetchall()
print(json.dumps({'observed':time.time(),'runtime':str(runtime),'rows':rows,'holds':reasons}))
'''

def inventory(catalog):
    files={};missing=[];invalid=[];ready=0
    for row in catalog['rows']:
        path=Path(row['descriptor'])
        if not path.is_file():
            missing.append(str(path));continue
        raw=path.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=row['sha256']:
            invalid.append({'event':row['event'],'reason':'descriptor_pin'});continue
        value=json.loads(raw)
        if value['event']!=row['event']:
            invalid.append({'event':row['event'],'reason':'descriptor_event'});continue
        dependencies={str(path):row['sha256'],value['delta']:value['delta_sha256'],**value['files']}
        manifest=Path(value['item']['manifest'])
        if manifest.is_file():
            evidence=manifest.read_bytes()
            if hashlib.sha256(evidence).hexdigest()!=value['files'][str(manifest)]:
                invalid.append({'event':row['event'],'reason':'manifest_pin'});continue
            for sample in json.loads(evidence)['payload']['samples']:
                frame=(manifest.parent/sample['file']).resolve()
                dependencies[str(frame)]=sample['sha256']
        complete=True
        for name,sha in dependencies.items():
            p=Path(name)
            if not p.is_relative_to(catalog['runtime']):
                invalid.append({'event':row['event'],'reason':'outside_runtime'});complete=False;continue
            if not p.is_file():missing.append(name);complete=False;continue
            prior=files.get(name)
            if prior and prior['sha256']!=sha:raise ValueError('conflicting_content_pin')
            files[name]={'sha256':sha,'bytes':p.stat().st_size}
        ready+=complete
    return {'catalog':catalog,'files':files,'descriptor_dependencies_present':ready,'missing':missing,'invalid':invalid}

if __name__=='__main__':
    catalog=remote('pumped-piglet',CODE,{})
    result=inventory(catalog)
    path=Path('/private/tmp/video-historical-index-inventory.json');path.write_text(json.dumps(result))
    print(json.dumps({'held':len(catalog['rows']),'hold_reason_types':sorted({r[0].split(':',1)[0] for r in catalog['holds']}),'present_on_mac':result['descriptor_dependencies_present'],
          'dependency_files':len(result['files']),'bytes':sum(x['bytes'] for x in result['files'].values()),
          'missing':len(result['missing']),'invalid':result['invalid'][:3],'receipt':str(path)}))
