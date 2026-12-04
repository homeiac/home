"""Locate original retained source and execution receipts on the optional Mac worker."""
import json
from pathlib import Path
import sys

if __name__ == '__main__':
    asset = sys.argv[1] if len(sys.argv)>1 else '0072c0c4-1669-42aa-b27d-154452db44bb'
    record = json.loads(Path('/private/tmp/mmaction2-evidence/native-outbox-'+asset+'.json').read_bytes())
    root = Path(record['runtime']); stage = next(s for s in record['stages'] if s['stage']=='joints')
    manifest = Path(stage['reference']); payload = json.loads(manifest.read_bytes())['payload']
    print(json.dumps({'payload_keys':list(payload),'source':{k:v for k,v in payload.items() if k not in ('samples','observations')},
                     'source_files':[str(p) for p in manifest.parent.parent.rglob('*.json')]}))
    receipt = root/'indexed-receipt.json'
    if receipt.exists():
        value = json.loads(receipt.read_bytes())
        print(json.dumps({'indexed_receipt_items':[item for item in value.get('completed',[]) if item['asset']==asset]}))
    print(json.dumps({'runtime_directories':[p.name for p in root.iterdir() if p.is_dir()]}))
