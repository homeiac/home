"""Measure the added capacity of a CPU-only Immich ML worker with identical JPEGs."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys


PREDICT = r"""
const input = [];
for await (const chunk of process.stdin) input.push(chunk);
const packet = JSON.parse(input.join(''));
const images = packet.images.map(value => Buffer.from(value, 'base64'));
const endpoints = {
  piglet: 'http://immich-machine-learning:3003',
  'still-fawn': 'http://immich-machine-learning-still-fawn:3003',
  'fun-bedbug': 'http://' + packet.candidate + ':3003',
};
const modelName = 'buffalo_l';
const entries = {'facial-recognition': {
  detection: {modelName, options: {minScore: 0.7}}, recognition: {modelName},
}};
const signatures = new Map();
async function predict(site, index, timeout) {
  const form = new FormData();
  form.set('entries', JSON.stringify(entries));
  form.set('image', new Blob([images[index]], {type: 'image/jpeg'}), 'retained.jpg');
  const begin = performance.now();
  const response = await fetch(endpoints[site] + '/predict',
    {method: 'POST', body: form, signal: AbortSignal.timeout(timeout)});
  if (!response.ok) throw Error(site + ' returned HTTP ' + response.status);
  const content = await response.json();
  const faces = content['facial-recognition'];
  if (!Array.isArray(faces)) throw Error(site + ' returned no face evidence');
  const signature = JSON.stringify([faces.length, content.imageWidth, content.imageHeight]);
  if (signatures.has(index) && signatures.get(index) !== signature) {
    throw Error(site + ' differed on face counts or image dimensions');
  }
  signatures.set(index, signature);
  return (performance.now() - begin) / 1000;
}

async function trial(sites) {
  const count = 3 * images.length;
  const durations = Object.fromEntries(sites.map(site => [site, []]));
  const start = performance.now();
  let position = 0;
  await Promise.all(sites.map(async site => {
    while (position < count) {
      const index = position++ % images.length;
      durations[site].push(await predict(site, index, 20000));
    }
  }));
  const seconds = (performance.now() - start) / 1000;
  const sitesMeasured = Object.fromEntries(Object.entries(durations).map(([site, values]) => [
    site, {frames: values.length, mean_seconds: values.reduce((a, b) => a + b, 0) / values.length},
  ]));
  return {frames: count, seconds, frames_per_minute: count * 60 / seconds, sites: sitesMeasured};
}

const baseline = ['piglet', 'still-fawn'];
const expanded = [...baseline, 'fun-bedbug'];
// Warm one model request per endpoint and exclude cold initialization.
const warm = Object.fromEntries(await Promise.all(expanded.map(async site => [
  site, await predict(site, 0, 180000),
])));
const trials = {baseline: [], expanded: []};
for (const arm of ['baseline', 'expanded', 'expanded', 'baseline']) {
  trials[arm].push(await trial(arm === 'baseline' ? baseline : expanded));
}
console.log(JSON.stringify({unique_frames: images.length, warm_seconds: warm,
  same_counts_and_dimensions: true, trials}));
"""


def corpus(root: Path) -> list[str]:
    """Select the first six distinct verified retained JPEGs from different assets."""
    result = []
    assets = set()
    paths = root.glob('face-backfill/runs/*/*/*/*/input-binding.json')
    for path in sorted(paths, key=lambda item: item.stat().st_mtime, reverse=True):
        if not (path.parent / 'result.json').exists() or not (path.parent / 'native-faces.json').exists():
            continue
        receipt = json.loads((path.parent / 'native-faces.json').read_text())
        binding = json.loads(path.read_text())
        if not receipt.get('faces'):
            continue
        sample_id = receipt['faces'][0]['sample_id']
        sample = next((item for item in binding['samples'] if item['id'] == sample_id), None)
        asset = path.parent.parent.name
        if asset in assets or not sample or not Path(sample['file']).exists():
            continue
        raw = Path(sample['file']).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sample['sha256']:
            raise ValueError('Retained frame digest changed')
        assets.add(asset)
        result.append(base64.b64encode(raw).decode())
        if len(result) == 6:
            return result
    raise ValueError('Need six digest-verified retained JPEGs')


def main() -> None:
    """Dispatch the private JPEGs in cluster and print only metrics."""
    kube = ['/var/lib/household-video/kubectl', '--kubeconfig', '/var/lib/household-video/kubeconfig',
            '-n', 'immich-pilot']
    candidate = json.loads(subprocess.check_output(kube + ['get', 'pod', 'face-capacity-ml-canary', '-o', 'json']))
    if candidate['spec']['nodeName'] != 'k3s-vm-fun-bedbug':
        raise ValueError('Unexpected ML canary node')
    command = kube + ['exec', '-i', 'deploy/immich-server', '--', 'node', '--input-type=module', '-e', PREDICT]
    payload = {'candidate': candidate['status']['podIP'], 'images': corpus(Path(sys.argv[2]))}
    result = subprocess.run(command, input=json.dumps(payload), text=True, capture_output=True, timeout=390)
    if result.returncode:
        raise RuntimeError(result.stderr[-1300:])
    print(result.stdout)


if __name__ == '__main__':
    main()
