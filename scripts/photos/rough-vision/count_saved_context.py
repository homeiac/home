"""Refresh or read PostgreSQL coverage without exporting media or text."""
import argparse
import json
from pathlib import Path

from enrichment_client import remote
from enrichment_repository import encoded
from rollout_io import seal


READ = r"""
from collections import Counter, defaultdict
import hashlib, json, pathlib, sqlite3, sys, time, uuid

request = json.load(sys.stdin)
sys.path.insert(0, str(pathlib.Path(request['server_script']).parent))
import rollout_store as store

database, snapshot = store.native()
if request['read_only']:
    with database() as db:
        db.execute('SET TRANSACTION READ ONLY')
        cursor = db.execute(request['query'])
        print(json.dumps([dict(zip([c.name for c in cursor.description], row))
                          for row in cursor.fetchall()]))
    sys.exit(0)

checked_at = time.time()
jobs, _ = snapshot()
cricket = {
    row if isinstance(row, str) else row.get('asset', row.get('id'))
    for row in json.loads(store.SCOPE.read_bytes())['members']
}
by_size = defaultdict(list)
ledger = pathlib.Path('/local-3TB-backup/photo-enrichment/audio-story/ledger.sqlite3')
with sqlite3.connect(ledger.as_uri() + '?mode=ro', uri=True) as db:
    db.execute('PRAGMA query_only=ON')
    for path, size, aliases, caption, state, transcript in db.execute(
        '''SELECT path,size_bytes,aliases,
           NULLIF(trim(visual_summary),'') IS NOT NULL,audio_state,
           CASE WHEN audio_state='speech' THEN transcript END FROM jobs'''
    ):
        segments = json.loads(transcript or '[]')
        has_text = any(isinstance(s, dict) and str(s.get('text') or '').strip()
                       for s in segments)
        by_size[size].append(([path, *json.loads(aliases or '[]')], caption, state, has_text))

counts = defaultdict(Counter)
seen = set()
rows = []
check_id = str(uuid.uuid4())
for job in jobs:
    asset = job['asset']
    if asset in seen:
        raise ValueError('duplicate native asset')
    seen.add(asset)
    groups = ('all', 'cricket' if asset in cricket else 'other')
    source_version = job['source_version']
    version_sha = hashlib.sha256(source_version.encode()).hexdigest() if source_version else None
    try:
        version = json.loads(job['source_version'])
        suffix = version[0].removeprefix('/external/gphotos/')
        matches = [row for row in by_size[version[2]] if any(
            p and (p == suffix or p.endswith('/' + suffix)) for p in row[0])]
    except (ValueError, TypeError, IndexError, KeyError, AttributeError):
        for group in groups:
            counts[group].update(['total', 'unmatchable_source', 'no_caption'])
        rows.append((check_id, asset, version_sha, asset in cricket, False, 'unmatchable_source'))
        continue

    # The context stage looks up audio via path/size-matched caption jobs.
    captions = [row for row in matches if row[1]]
    states = {row[2] for row in captions}
    if any(row[2] == 'speech' and row[3] for row in captions):
        disposition = 'transcript_saved'
    elif 'speech' in states:
        disposition = 'speech_missing_text'
    elif states and states <= {'no_speech', 'no_audio'}:
        disposition = 'no_speech_or_audio'
    elif 'uncertain_speech' in states:
        disposition = 'uncertain_speech'
    elif captions:
        disposition = 'audio_unresolved'
    else:
        disposition = 'no_matching_caption_job'
    for group in groups:
        counts[group].update(['total', disposition, 'caption_saved' if captions else 'no_caption'])
    rows.append((check_id, asset, version_sha, asset in cricket, bool(captions), disposition))

if not rows:
    raise ValueError('empty native inventory')
with database() as db:
    db.execute("SET LOCAL lock_timeout = '5s'")
    db.execute("SET LOCAL statement_timeout = '15s'")
    db.execute('SELECT pg_advisory_xact_lock(824194631)')
    db.execute(request['schema'])
    db.execute('''INSERT INTO household_video_action_evaluation.saved_context_checks
                  (check_id, checked_at, matching_rule) VALUES (%s,to_timestamp(%s),%s)''',
               (check_id, checked_at, 'audio-story-caption-path-or-alias-plus-size-v1'))
    with db.cursor() as cursor:
        cursor.executemany('''INSERT INTO household_video_action_evaluation.saved_context_video_coverage
            (check_id, asset, source_version_sha256, cricket, caption_saved, audio_disposition)
            VALUES (%s,%s,%s,%s,%s,%s)''', rows)
    written = db.execute('''SELECT count(*)
        FROM household_video_action_evaluation.saved_context_video_coverage
        WHERE check_id=%s''', (check_id,)).fetchone()[0]
    if written != len(rows):
        raise ValueError('coverage row count mismatch')

print(json.dumps({'check_id': check_id, 'checked_at': checked_at, 'counts': counts,
                  'cricket_scope': len(cricket), 'cricket_outside_native': len(cricket-seen)}))
"""


def main() -> None:
    """Use the existing Piglet route to refresh or query coverage."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--read', action='store_true', help='Query the latest committed check only')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_bytes())
    config = plan.get('transport_config', plan)
    directory = Path(__file__).parent
    result = remote('pumped-piglet', READ, {
        'server_script': config['server_script'],
        'schema': (directory / 'saved_context_coverage_schema.sql').read_text(),
        'query': (directory / 'saved_context_coverage.sql').read_text(),
        'read_only': args.read,
    })
    seal(args.output, encoded(result))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
