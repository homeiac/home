"""Prepare an immutable optional Mac executor bundle; no queue or service changes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--owner-release', type=Path, required=True)
    p.add_argument('--transport-release', type=Path, required=True)
    p.add_argument('--old-consumer-config', type=Path, required=True)
    p.add_argument('--adopter-config', type=Path, required=True)
    p.add_argument('--python', type=Path, required=True)
    p.add_argument('--destination', type=Path, required=True)
    a = p.parse_args()
    if a.destination.exists(): raise ValueError('new_immutable_bundle_required')
    a.destination.mkdir(parents=True, mode=0o700)
    library = a.destination / 'library'; library.mkdir()
    for name in ('cricket',):
        shutil.copytree(a.owner_release / 'scripts/knowledge-index' / name, library / name,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copytree(a.transport_release / 'photo_geometry', library / 'photo_geometry',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copytree(a.owner_release / 'scripts/perf', a.destination / 'perf',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    old = json.loads(a.old_consumer_config.read_bytes())
    # The owner bundle deliberately excludes executable remote-verifier helpers.
    # Retain the existing Mac runtime's additional modules without replacing any
    # pinned owner/planner/runner module.
    previous = Path(old['worker_release']) / 'scripts/knowledge-index/cricket'
    for source in previous.glob('*.py'):
        target = library / 'cricket' / source.name
        if not target.exists():
            expected = old['pins'].get(str(source))
            if expected != hashlib.sha256(source.read_bytes()).hexdigest():
                raise ValueError('previous_runtime_pin:' + source.name)
            shutil.copyfile(source, target)
    adopter = json.loads(a.adopter_config.read_bytes())
    source = a.adopter_config.parent / 'scripts/knowledge-index/cricket/remote_video.py'
    if adopter['pins'].get(str(source)) != hashlib.sha256(source.read_bytes()).hexdigest():
        raise ValueError('adopter_runtime_pin')
    shutil.copyfile(source, library / 'cricket/remote_video.py')
    params = {key: old[key] for key in ('person_models', 'pose_models')}
    for key in ('ffmpeg', 'ffprobe'):
        path = shutil.which(key)
        if not path: raise ValueError('missing_' + key)
        params[key] = str(Path(path).resolve())
    env = {**os.environ, 'PYTHONPATH': str(library) + ':' + str(a.destination / 'perf'),
           'PYTHONDONTWRITEBYTECODE': '1'}
    command = [str(a.python), '-m', 'cricket.independent_chunks', '--qualify-profile']
    for key, value in params.items(): command += ['--' + key.replace('_', '-'), value]
    result = subprocess.run(command, env=env, capture_output=True, check=True, timeout=60)
    profile = json.loads(result.stdout)
    (a.destination / 'profile.json').write_bytes(result.stdout)
    config = {'parameters': params, 'python': str(a.python),
              'module_paths': [str(library), str(a.destination / 'perf')],
              'execution_profile': profile}
    (a.destination / 'runtime.json').write_text(json.dumps(config, sort_keys=True))
    pins = {str(f.relative_to(a.destination)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in a.destination.rglob('*') if f.is_file()}
    (a.destination / 'files.json').write_text(json.dumps(pins, sort_keys=True))
    print(json.dumps({'prepared': str(a.destination), 'files': len(pins), 'queue_mutations': 0}))


if __name__ == '__main__': main()
