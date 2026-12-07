#!/usr/bin/env python3
"""Inspect saved OpenLABEL action revisions through the database operator, read-only.

Credentials remain inside the existing Kubernetes database container. This reports
source bindings, action types and relation counts, never media or raw captions.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from uuid import UUID

from provision_k8s import KUB


def main() -> None:
    """Distinguish missing saved mappings from a missing reader table grant."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset', required=True, type=UUID)
    args = parser.parse_args()
    os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    sql = """BEGIN READ ONLY;
SET LOCAL statement_timeout='15s';
SELECT json_build_object('reader_can_select',
 has_table_privilege('video_summary_reader','public.openlabel_album_scene','SELECT'));
SELECT json_build_object('revision',revision,'digest',digest,
 'metadata',scene->'openlabel'->'metadata',
 'action_types',(SELECT json_agg(DISTINCT a->>'type')
 FROM jsonb_each(coalesce(scene->'openlabel'->'actions','{}'::jsonb)) AS t(k,a)),
 'actions',(SELECT count(*) FROM jsonb_each(coalesce(scene->'openlabel'->'actions','{}'::jsonb))),
 'relations',(SELECT count(*) FROM jsonb_each(coalesce(scene->'openlabel'->'relations','{}'::jsonb))))
FROM (SELECT DISTINCT ON(album) * FROM public.openlabel_album_scene
 WHERE asset=:'asset'::uuid ORDER BY album,revision DESC) latest;
COMMIT;
"""
    result = subprocess.run(KUB + ['exec','-i','-n','database','postgres-postgresql-0','--',
        'psql','-XqAt','-v','ON_ERROR_STOP=1','-v','asset='+str(args.asset),
        '-U','postgres','-d','photo_enrichment'], input=sql, text=True,
        capture_output=True, check=True)
    print(json.dumps({'observations':[json.loads(line) for line in result.stdout.splitlines() if line]}, indent=2))


if __name__ == '__main__':
    main()
