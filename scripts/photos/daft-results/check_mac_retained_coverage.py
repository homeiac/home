"""Locate existing Mac copies of missing completed-video receipts; no model work."""
import json
from pathlib import Path

if __name__ == '__main__':
    data = json.loads(Path('/private/tmp/video-coverage-current.json').read_bytes())
    rows = []
    for row in data.get('gaps', []):
        reference = row['joints'].get('reference')
        if reference:
            path = Path(reference)
            rows.append({'asset': row['asset'], 'reference': reference, 'mac_present': path.is_file()})
    Path('/private/tmp/video-coverage-mac-locations.json').write_text(json.dumps(rows, indent=2))
    print(json.dumps({'missing_on_piglet': len(rows), 'present_on_mac': sum(r['mac_present'] for r in rows)}))
