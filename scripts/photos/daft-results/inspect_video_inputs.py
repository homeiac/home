"""Check the real canonical Daft intake without writing claims or starting models."""
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'server-migration'))
from start_handoff import remote

if __name__=='__main__':
    result=remote('pumped-piglet',(HERE/'video_inputs.py').read_text(),{'profile':'intake-inspection'})
    (HERE/'private/video-intake.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({'videos':len(result['videos']),'failures':result['failures'],
        'sources':[{'asset':v['asset'],'worker_source':v.get('worker_source'),'duration':v.get('duration')} for v in result['videos']]}))
