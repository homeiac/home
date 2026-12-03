"""Checksum-pinned private libpq runtime; reuse existing service/pass files."""
import hashlib
import io
import json
from pathlib import Path
import urllib.request
import zipfile


def install(manifest, parent):
    encoded=json.dumps(manifest,sort_keys=True).encode()
    root=Path(parent)/hashlib.sha256(encoded).hexdigest();site=root/'site';marker=root/'installed.json'
    if marker.exists():
        if marker.read_bytes()!=encoded:raise ValueError('pg_client_manifest_changed')
        return site
    site.mkdir(parents=True,exist_ok=True,mode=0o700)
    for wheel in manifest:
        if not wheel['url'].startswith('https://files.pythonhosted.org/'):
            raise ValueError('pg_client_source')
        cache=Path(parent)/'wheels'/wheel['sha256'];cache.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        raw=cache.read_bytes() if cache.exists() else urllib.request.urlopen(wheel['url'],timeout=30).read()
        if hashlib.sha256(raw).hexdigest()!=wheel['sha256']:raise ValueError('pg_client_wheel_digest')
        if not cache.exists():cache.write_bytes(raw);cache.chmod(0o600)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for name in archive.namelist():
                if not (site/name).resolve().is_relative_to(site.resolve()):raise ValueError('pg_client_archive_scope')
            archive.extractall(site)
    marker.write_bytes(encoded);marker.chmod(0o600)
    return site


def execute(connection, stream):
    """Stream existing COPY text through libpq, not a Kubernetes exec tunnel."""
    results=[]
    with connection.cursor() as cursor:
        def statements(text):
            if not text.strip():return
            cursor.execute(text,prepare=False)
            while True:
                if cursor.description and len(cursor.description)==1 and cursor.description[0].type_code in (114,3802):
                    results.extend(row[0] for row in cursor.fetchall())
                if not cursor.nextset():break
        pending=[]
        for line in stream:
            if line.startswith('COPY '):
                statements(''.join(pending));pending=[]
                with cursor.copy(line.strip()) as copy:
                    for row in stream:
                        if row=='\\.\n':break
                        copy.write(row.encode('utf-8'))
                    else:raise ValueError('pg_copy_terminator_missing')
            else:pending.append(line)
        statements(''.join(pending))
    return results
