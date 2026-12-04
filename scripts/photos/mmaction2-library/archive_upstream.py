"""Archive pinned upstream API/config/license evidence before integration."""
import hashlib
import json
from pathlib import Path
import urllib.request

SOURCES = {
    'openlabel-schema.json': 'https://raw.githubusercontent.com/Vicomtech/video-content-description-VCD/master/schema/openlabel_json_schema-v1.0.0.json',
    'byte_tracker.py': 'https://raw.githubusercontent.com/ultralytics/ultralytics/v8.3.40/ultralytics/trackers/byte_tracker.py',
    'bytetrack.yaml': 'https://raw.githubusercontent.com/ultralytics/ultralytics/v8.3.40/ultralytics/cfg/trackers/bytetrack.yaml',
    'ultralytics-LICENSE': 'https://raw.githubusercontent.com/ultralytics/ultralytics/v8.3.40/LICENSE',
    'scenedetect.whl': 'https://files.pythonhosted.org/packages/b1/5b/2294ea44b3b2264a50b82a55a3822837a04cb779c873fc168844f36f5b46/scenedetect-0.6.7.1-py3-none-any.whl',
    'posec3d-config.py': 'https://raw.githubusercontent.com/open-mmlab/mmaction2/4d6c93474730cad2f25e51109adcf96824efc7a3/configs/skeleton/posec3d/slowonly_r50_8xb16-u48-240e_ntu60-xsub-keypoint.py',
    'mmaction-LICENSE': 'https://raw.githubusercontent.com/open-mmlab/mmaction2/4d6c93474730cad2f25e51109adcf96824efc7a3/LICENSE',
}

if __name__ == '__main__':
    import time
    root = Path('/private/tmp/mmaction2-evidence/upstream')
    root.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, url in SOURCES.items():
        path = root / name
        if not path.exists():
            with urllib.request.urlopen(url, timeout=30) as response:
                path.write_bytes(response.read())
        manifest[name] = {'url': url, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    import zipfile
    with zipfile.ZipFile(root/'scenedetect.whl') as wheel:
        for name in ('scenedetect/detectors/content_detector.py', 'scenedetect-0.6.7.1.dist-info/licenses/LICENSE'):
            (root/Path(name).name).write_bytes(wheel.read(name))
    result = {'observed_ns': time.time_ns(), 'files': manifest}
    (root/'manifest.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
