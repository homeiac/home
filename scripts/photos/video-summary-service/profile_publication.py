#!/usr/bin/env python3
"""Time a catalog evidence packet and pure composition without publishing it."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from provision_k8s import KUB
from publication_operator import publisher_pod


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offset', type=int, default=0)
    args = parser.parse_args()
    if args.offset < 0:
        parser.error('offset must be nonnegative')
    os.environ.setdefault('KUBECONFIG', str(Path.home() / 'kubeconfig'))
    cron = json.loads(subprocess.check_output(KUB + ['get', 'cronjob', 'video-summary-publisher',
                                                    '-n', 'video-summary', '-o', 'json']))
    pods = json.loads(subprocess.check_output(KUB + ['get', 'pods', '-n', 'video-summary',
        '-l', 'app=video-summary-publisher', '-o', 'json']))['items']
    pod, _ = publisher_pod(cron, pods)
    code = 'offset=' + repr(args.offset) + '\n' + r'''
import copy, json, time, cProfile, pstats
from video_summary_service import api, reader, publications
asset = api.query_catalog('all', None)[offset]['asset']
profile = cProfile.Profile()
def report(stage, start):
    print(json.dumps({'stage': stage, 'seconds': round(time.monotonic()-start, 3)}), flush=True)
start = time.monotonic()
with api.read_database('20s') as db: rows = reader.by_video(db, api.SCHEMA, asset)
report('pipeline', start)
start = time.monotonic(); api.enrich(rows); report('immich', start)
start = time.monotonic()
with api.read_database('8s') as db: api.gps_enrichment(db, rows)
report('gps', start)
if len(rows) != 1: raise ValueError('single_current_row_required')
row = rows[0]
start = time.monotonic(); publications.key(row); report('fingerprint', start)
start = time.monotonic(); value = copy.deepcopy(row); report('copy', start)
start = time.monotonic(); profile.enable(); reader.consolidate([value]); profile.disable(); report('compose', start)
stats = pstats.Stats(profile)
top = sorted(stats.stats.items(), key=lambda pair: pair[1][3], reverse=True)[:12]
print(json.dumps({'profile': [{'function': key[2], 'calls': value[1], 'cumulative_seconds': value[3]}
    for key, value in top]}), flush=True)
'''
    subprocess.run(KUB + ['exec', '-i', '-n', 'video-summary', pod, '-c', 'publisher', '--',
                         'python', '-'], input=code, text=True, check=True)


if __name__ == '__main__':
    main()
