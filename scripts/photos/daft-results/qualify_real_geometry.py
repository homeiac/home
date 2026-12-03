"""Qualify the exact retained phone bytes against FFmpeg's display transform.

One diagnostic frame per source verifies geometry only; no model runs or queue
mutations. The read-only operation is server-owned and writes a durable receipt.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def qualify() -> None:
    """Compare pixels and dimensions with automatic native display orientation."""
    import importlib.util
    import re
    state = Path('/var/lib/household-video/coordinator-v1')
    cfg = json.loads((state/'provider-config.json').read_bytes())
    schedule = json.loads((Path(cfg['root'])/'schedule/scheduler.json').read_bytes())
    probe = '/var/tmp/household-video-decoder-1baa4ab43583a6c9/ffprobe'
    ffmpeg = str(Path(probe).with_name('ffmpeg'))
    path = Path(__file__).with_name('display_geometry.py')
    spec = importlib.util.spec_from_file_location('candidate_geometry', path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    rows = []
    for parent in schedule['parents']:
        if parent['state'] != 'active' or 'enrollment' not in parent: continue
        enrollment = parent['enrollment']; source = enrollment['source']
        metadata = json.loads(subprocess.check_output([probe, '-v', 'error', '-select_streams', 'v:0', '-show_streams', '-of', 'json', source], timeout=30))['streams'][0]
        transform, width, height, geometry = module.geometry(metadata, 960)
        common = [ffmpeg, '-hide_banner', '-nostdin', '-threads', '1', '-filter_threads', '1']
        tail = ['-frames:v', '1', '-an', '-threads', '1', '-f', 'rawvideo', '-pix_fmt', 'bgr24', 'pipe:1']
        manual = subprocess.run(common + ['-noautorotate', '-i', source, '-vf', 'showinfo,'+transform+f'scale={width}:{height}'] + tail, capture_output=True, check=True, timeout=40)
        automatic = subprocess.run(common + ['-i', source, '-vf', f'scale={width}:{height}'] + tail, capture_output=True, check=True, timeout=40)
        sizes = re.findall(rb' s:(\d+)x(\d+)', manual.stderr)
        decoded = list(map(int, sizes[0]))
        expected = geometry.get('cropped_extent', geometry['source'])
        if decoded != expected: raise ValueError('native_cropping_mismatch:'+enrollment['plan']['asset']+':'+str(decoded)+':'+str(expected))
        if manual.stdout != automatic.stdout or len(manual.stdout) != width*height*3:
            raise ValueError('native_display_pixels_mismatch:'+enrollment['plan']['asset'])
        rows.append({'asset': enrollment['plan']['asset'], 'source_sha256': enrollment['plan']['source_sha256'],
                     'decoded_extent': decoded, 'output': [width, height], 'pixels_sha256': hashlib.sha256(manual.stdout).hexdigest(),
                     'native_display_exact_match': True, 'geometry': geometry})
    result = {'geometry_sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'sources': rows,
              'models_run': 0, 'claims_mutated': 0}
    output = Path('/var/lib/household-video-daft/geometry-qualified.json')
    output.write_text(json.dumps(result, indent=2))
    print(json.dumps({'sources': len(rows), 'receipt': str(output), 'geometry_sha256': result['geometry_sha256']}), flush=True)


if __name__ == '__main__':
    if '--on-host' in sys.argv: qualify()
    else:
        sys.path.insert(0, str(HERE.parent / 'server-migration'))
        from start_handoff import INSTALL, remote
        files = {'qualify_real_geometry.py': Path(__file__).read_text(),
                 'display_geometry.py': (HERE.parent/'server-migration/display_geometry.py').read_text()}
        pin = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
        installed = remote('pumped-piglet', INSTALL, {'bundle': pin, 'files': files})
        launch = "import json,subprocess,sys;p=json.load(sys.stdin);unit='household-video-real-geometry-'+p['pin'][:12];subprocess.run(['systemd-run','--unit='+unit,'--collect','--property=CPUQuota=100%','--property=Nice=19','/var/lib/household-video-daft/venv/bin/python',p['script'],'--on-host'],check=True);print(json.dumps({'unit':unit}))"
        print(json.dumps(remote('pumped-piglet', launch, {'pin': pin, 'script': installed['qualify_real_geometry.py']})))
