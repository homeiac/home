"""Report retained worker progress without exposing prompts or source media."""
import argparse
import json
from pathlib import Path

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);a=p.parse_args();c=json.loads(a.config.read_bytes());rows=[]
 for folder in Path(c['worker_root']).glob('*/tasks/*/*'):
  task=json.loads((folder/'task.json').read_bytes());inp=json.loads((folder/'input.json').read_bytes()) if (folder/'input.json').exists() else {}
  rows.append({'owner':task['owner'],'task':task['id'],'kind':task['kind'],'asset':task['asset'],'root':str(folder),
   'input_frames':len(inp.get('samples',inp.get('panels',[]))),'retained_frames':len(list((folder/'frames').glob('*.jpg'))),
   'process':json.loads((folder/'process.json').read_bytes()) if (folder/'process.json').exists() else None,
   'files':[f.name for f in folder.iterdir() if f.is_file()],
   'failure':json.loads((folder/'failure.json').read_bytes()) if (folder/'failure.json').exists() else None})
 print(json.dumps(rows,indent=2))
