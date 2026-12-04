#!/usr/bin/env bash
# Optional worker interpreter only; no coordinator or global package changes.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MAC_ACTION_ROOT="${MAC_ACTION_ROOT:-/private/tmp/mmaction2-mac-runtime}"
mkdir -p "$MAC_ACTION_ROOT"
python -m venv "$MAC_ACTION_ROOT/venv"
"$MAC_ACTION_ROOT/venv/bin/python" -m pip install --disable-pip-version-check \
  torch==2.1.2 torchvision==0.16.2 numpy==1.26.4 mmcv-lite==2.1.0 mmengine==0.10.7 \
  timm==0.9.16 importlib-metadata==8.5.0 einops==0.8.0 scipy==1.11.4 \
  opencv-python-headless==4.10.0.84 Pillow==11.1.0
"$MAC_ACTION_ROOT/venv/bin/python" - <<'PY'
import json, torch
checks={}
for device in ['cpu']+(['mps'] if torch.backends.mps.is_available() else []):
    try:
        model=torch.nn.Conv3d(17,32,3,padding=1).to(device)
        output=model(torch.zeros(1,17,48,16,16,device=device))
        checks[device]={'conv3d':True,'shape':list(output.shape)}
    except Exception as error:
        checks[device]={'conv3d':False,'error':type(error).__name__,'detail':str(error)[:300]}
print(json.dumps({'torch':torch.__version__,'checks':checks}))
PY
