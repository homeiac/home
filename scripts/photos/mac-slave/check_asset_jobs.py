"""Read exact optional-slave request failures for one asset, never signal jobs."""
import argparse
import json
from pathlib import Path
import plistlib
import uuid

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('asset',type=lambda value:str(uuid.UUID(value)));args=parser.parse_args()
    agent=Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist'
    unit=plistlib.loads(agent.read_bytes());cfg=json.loads(Path(unit['ProgramArguments'][-1]).read_bytes());root=Path(cfg['root']);rows=[]
    for path in (root/'jobs').glob('*/request.json'):
        request=json.loads(path.read_bytes())
        if request.get('plan',{}).get('asset')!=args.asset:continue
        folder=path.parent;row={'operation':folder.name,'interval':request.get('interval'),'request_sha256':__import__('hashlib').sha256(path.read_bytes()).hexdigest()}
        for name in ('failed.json','completed.json','process.json'):
            item=folder/name
            if item.is_file():row[name]=json.loads(item.read_bytes())
        for name in ('stderr','stdout'):
            item=folder/name
            if item.is_file():
                with item.open('rb') as stream:stream.seek(max(0,item.stat().st_size-5000));row[name]=stream.read().decode(errors='replace')
        rows.append(row)
    value={'asset':args.asset,'jobs':sorted(rows,key=lambda row:row.get('process.json',{}).get('started',0))}
    Path('/private/tmp/video-mac-asset-'+args.asset+'.json').write_text(json.dumps(value,indent=2))
    print(json.dumps(value))
