"""Install persistent Piglet services from a frozen, reviewable source revision."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'server-migration'))
from start_handoff import remote

INSTALL = r'''import hashlib,json,pathlib,subprocess,sys
p=json.load(sys.stdin);base=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library')
revision=hashlib.sha256(json.dumps(p['files'],sort_keys=True).encode()).hexdigest();code=base/'releases'/revision;code.mkdir(parents=True,exist_ok=True)
for name,value in p['files'].items():
 f=code/name;f.parent.mkdir(parents=True,exist_ok=True)
 if f.exists() and f.read_text()!=value:raise ValueError('immutable_code_changed')
 f.write_text(value)
root=base/'library';root.mkdir(exist_ok=True)
(root/'config.json').write_text(json.dumps({'runtime_root':str(base/'standalone-runtime'), 'retained_runs':p['retained_runs'],'face_registries':p['face_registries']}))
(root/'openlabel-schema.json').write_text(p['schema'])
bootstrap=base/'bootstrap-library.py'
bootstrap.write_text('import sys,pathlib,subprocess\nsys.path.insert(0,'+repr(str(code))+')\nfrom runtime_archive import freeze\nfrom source_inputs import database\nfrom publish_result import current_selection\nroot=pathlib.Path('+repr(str(base/'standalone-runtime'))+')\nif not (root/"archive.json").exists():freeze(root,pathlib.Path('+repr(p['runtime'])+'))\nwith database() as db: current_selection(db)\nsubprocess.run(["systemctl","start","household-mmaction-library.service","household-mmaction-metrics.service"],check=True)\n')
for name,script in [('library','library.py'),('metrics','metrics.py'),('faces','face_library.py')]:
 unit='household-mmaction-'+name+'.service';path=pathlib.Path('/etc/systemd/system')/unit
 text='[Unit]\nDescription=Household MMAction2 '+name+' via Daft\nAfter=network-online.target\nWants=network-online.target\n[Service]\nType=simple\nExecStart=/usr/bin/python3 '+str(code/script)+' '+str(root)+'\nRestart=on-failure\nRestartSec=30\nNice=10\nEnvironment=OMP_NUM_THREADS=1\nStandardOutput=append:'+str(root/(name+'.log'))+'\nStandardError=append:'+str(root/(name+'.log'))+'\n[Install]\nWantedBy=multi-user.target\n'
 if path.exists(): (root/(unit+'.previous')).write_text(path.read_text())
 path.write_text(text)
subprocess.run(['systemctl','daemon-reload'],check=True)
subprocess.run(['systemctl','enable','household-mmaction-library.service','household-mmaction-metrics.service','household-mmaction-faces.service'],check=True)
unit='household-mmaction-bootstrap-'+revision[:12]
if not p.get('stage_only'):subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=Nice=10','--property=StandardOutput=append:'+str(root/'bootstrap.log'),'--property=StandardError=append:'+str(root/'bootstrap.log'),'/usr/bin/python3',str(bootstrap)],check=True)
print(json.dumps({'root':str(root),'code':str(code),'revision':revision,'bootstrap_unit':unit,'runtime_root':str(base/'standalone-runtime'),'mac_required':False}))'''


if __name__ == '__main__':
    here = Path(__file__).resolve().parent
    policy = json.loads((here.parent/'workload-policy.json').read_bytes())
    if not policy['legacy_enrichment_enabled']:
        raise SystemExit('Legacy enrichment is disabled by workload-policy.json; rough indexing remains enabled.')
    names = ('library.py', 'metrics.py', 'runtime_archive.py', 'repair_runtime.py', 'publish_result.py', 'openlabel_actions.py',
             'run_pipeline.py', 'contracts.py', 'daft_stage.py', 'source_inputs.py', 'run_canary.py', 'native_faces.py', 'face_library.py')
    files = {n: (here/n).read_text() for n in names}
    shared = here.parents[1]/'knowledge-index'
    for name in ('openlabel_album.py', 'person_references.py'):
        files[name] = (shared/'memory-acceptance'/name).read_text()
    files['vocabulary.py'] = (shared/'cricket/vocabulary.py').read_text()
    for name in ('__init__.py', 'immich_frames.py', 'face_context.py', 'tracking.py', 'ledger.py', 'prepare.py', 'evidence.py'):
        files['cricket/'+name] = (shared/'cricket'/name).read_text()
    canary = json.loads(Path('/private/tmp/mmaction2-evidence/canary-start.json').read_bytes())['root']
    faces = json.loads(Path('/private/tmp/mmaction2-evidence/face-start.json').read_bytes())['root']
    asset = '08b4b842-3989-44bd-8f32-0695bd8b14aa'
    packet = {'files': files, 'schema': Path('/private/tmp/mmaction2-evidence/upstream/openlabel-schema.json').read_text(),
              'runtime': json.loads(Path('/private/tmp/mmaction2-evidence/runtime-start.json').read_bytes())['root'],
              'retained_runs': {asset: canary}, 'face_registries': {asset: faces+'/faces/'+asset+'.json'}, 'stage_only': '--stage-only' in sys.argv}
    result = remote('pumped-piglet', INSTALL, packet)
    Path('/private/tmp/mmaction2-evidence/'+('library-staged.json' if packet['stage_only'] else 'library-start.json')).write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
