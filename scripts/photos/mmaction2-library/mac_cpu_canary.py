"""One retained actor window through Daft and upstream PoseC3D on Mac CPU."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

ROOT = Path('/private/tmp/mmaction2-mac-runtime')
WEIGHT_SHA = '38db104be0139bc2d57d662031de2e59eaa5302b6d33548628de1bf4af2a0f9d'
URL = 'https://download.openmmlab.com/mmaction/v1.0/skeleton/posec3d/slowonly_r50_8xb16-u48-240e_ntu60-xsub-keypoint/slowonly_r50_8xb16-u48-240e_ntu60-xsub-keypoint_20220815-38db104b.pth'


def infer() -> None:
    import numpy as np
    import torch
    from mmaction.apis import init_recognizer, inference_recognizer
    from mmengine.config import Config
    from contracts import pose_support, resample_indices
    torch.set_num_threads(2)
    original = Path('/private/tmp/mmaction2-evidence/canary/model-result.json')
    raw = json.loads(original.read_bytes()); lookup = {o['id']: o for o in raw['observations']}
    window = next(w for w in raw['windows'] if w['status'] == 'ready' and pose_support([lookup[k] for k in w['observations']])['sufficient'])
    rows = [lookup[k] for k in window['observations']]
    mapping = resample_indices([r['time'] for r in rows])
    xy = np.asarray([[rows[i]['xy'] for i in mapping['indices']]], dtype=np.float32)
    scores = np.asarray([[rows[i]['scores'] for i in mapping['indices']]], dtype=np.float32)
    xy[scores < .5] = 0; scores[scores < .5] = 0
    width, height = rows[0]['geometry']['output']
    source = next((ROOT/'upstream').glob('mmaction2-*'))
    config = source/'configs/skeleton/posec3d/slowonly_r50_8xb16-u48-240e_ntu60-xsub-keypoint.py'
    cfg = Config.fromfile(str(config)); cfg.model['test_cfg'] = {'max_testing_views': 1}
    model = init_recognizer(cfg, str(ROOT/'ntu60.pth'), device='cpu')
    started = time.time()
    with torch.inference_mode():
        prediction = inference_recognizer(model, {'frame_dir': window['id'], 'label': -1, 'img_shape': (height, width),
            'original_shape': (height, width), 'start_index': 0, 'modality': 'Pose', 'total_frames': 48,
            'keypoint': xy, 'keypoint_score': scores})
    result = {'mode': 'backend_qualification_only', 'source_sha256': raw['source_sha256'], 'window': window['id'],
              'input_receipt_sha256': hashlib.sha256(original.read_bytes()).hexdigest(), 'weights_sha256': WEIGHT_SHA,
              'device': str(prediction.pred_score.device), 'model_device': str(next(model.parameters()).device),
              'torch': torch.__version__, 'seconds': time.time()-started, 'scores': prediction.pred_score.tolist(),
              'production_completion_credit': 0, 'observed': time.time()}
    (ROOT/'cpu-result.json').write_text(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    if '--infer' in sys.argv:
        infer()
    else:
        import daft
        path = ROOT/'ntu60.pth'
        if not path.exists():
            with urllib.request.urlopen(URL, timeout=90) as response: path.write_bytes(response.read())
        if hashlib.sha256(path.read_bytes()).hexdigest() != WEIGHT_SHA: raise ValueError('weights_changed')
        @daft.func(return_dtype=daft.DataType.string())
        def execute(_):
            with (ROOT/'cpu.log').open('a') as log:
                subprocess.run([str(ROOT/'venv/bin/python'), str(Path(__file__).resolve()), '--infer'],
                    check=True, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, 'OMP_NUM_THREADS': '2'}, timeout=300)
            return (ROOT/'cpu-result.json').read_text()
        frame = daft.from_pylist([{'job': 'one-retained-window'}])
        result = json.loads(frame.select(execute(frame['job']).alias('result')).to_arrow().to_pylist()[0]['result'])
        result['daft'] = daft.__version__
        (ROOT/'daft-result.json').write_text(json.dumps(result, sort_keys=True))
        print(json.dumps({k: v for k, v in result.items() if k != 'scores'}))
