"""Read AMD/NVIDIA ownership and live capacity; never open a passed-through host GPU."""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'daft-results'))
from check_gpus import remote, CODE, GUEST, HOST_GUEST

if __name__ == '__main__':
    output = {}
    for name, host, code, packet in (
        ('nvidia', 'pumped-piglet', CODE, {'target': 'PUMPED_PIGLET', 'guest': GUEST}),
        ('amd', 'still-fawn', HOST_GUEST, {'guest': GUEST}),
    ):
        try:
            output[name] = remote(host, code, packet)
        except Exception as error:
            output[name] = {'error': type(error).__name__}
    Path('/private/tmp/mmaction2-evidence/devices.json').write_text(json.dumps(output, indent=2))
    print(json.dumps(output))
