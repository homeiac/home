"""Read the optional worker's selected geometry and recent real failures."""
import hashlib
import json
from pathlib import Path
import plistlib

if __name__=='__main__':
 agent=plistlib.loads((Path.home()/'Library/LaunchAgents/com.panderosystems.household-video-slave.plist').read_bytes())
 cfg=json.loads(Path(agent['ProgramArguments'][-1]).read_bytes());root=Path(cfg['root'])
 failed=sorted((root/'jobs').glob('*/failed.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:4]
 out={'geometry':cfg['execution_profile']['code_sha256'].get('cricket.display_geometry'),
  'worker_sha256':hashlib.sha256(Path(agent['ProgramArguments'][1]).read_bytes()).hexdigest(),
  'server_script':cfg['server_script'],'recent_failures':[]}
 for path in failed:
  task=json.loads((path.parent/'task.json').read_bytes());err=path.parent/'stderr'
  out['recent_failures'].append({'operation':path.parent.name,'modified':path.stat().st_mtime,
   'request_sha256':task['request_sha256'],'geometry':task['request']['execution_profile']['code_sha256'].get('cricket.display_geometry'),
   'stderr':err.read_text(errors='replace')[-2000:] if err.exists() else ''})
 Path('/private/tmp/video-mac-runtime.json').write_text(json.dumps(out,indent=2));print(json.dumps(out))
