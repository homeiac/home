"""Qualify pinned upstream imports on the optional isolated Mac worker."""
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
import urllib.request

ROOT = Path('/private/tmp/mmaction2-mac-runtime')
SHA = '17950e6cad2762b93e8e21c42a887297c3c03a8f35a450534e626898134e872c'
URL = 'https://codeload.github.com/open-mmlab/mmaction2/tar.gz/4d6c93474730cad2f25e51109adcf96824efc7a3'

if __name__ == '__main__':
    path = ROOT/'mmaction2-source.tar.gz'
    if not path.exists():
        with urllib.request.urlopen(URL, timeout=30) as response: path.write_bytes(response.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA: raise ValueError('upstream_source_changed')
    with tarfile.open(path) as source: source.extractall(ROOT/'upstream', filter='data')
    upstream = next((ROOT/'upstream').glob('mmaction2-*'))
    site = next((ROOT/'venv/lib').glob('python*/site-packages'))
    (site/'mmaction-upstream.pth').write_text(str(upstream)+'\n')
    result = subprocess.run([str(ROOT/'venv/bin/python'), '-c',
        'import torch; from mmaction.apis import init_recognizer; print("upstream_import_qualified", torch.__version__)'], capture_output=True, text=True)
    value = {'exit': result.returncode, 'source_sha256': SHA, 'stdout': result.stdout, 'stderr': result.stderr,
             'model_calls': 0, 'qualified': result.returncode == 0}
    (ROOT/'imports.json').write_text(json.dumps(value, indent=2)); print(json.dumps(value))
