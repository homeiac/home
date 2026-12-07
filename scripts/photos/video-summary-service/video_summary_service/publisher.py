"""Kubernetes batch entry point for durable consolidated summary publication."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime,timezone
import json
import logging
import os
import sys
import time
from uuid import UUID,uuid4

import psycopg
from . import api, publications

LOGGER=logging.getLogger(__name__)


def writer():
    """Use a dedicated INSERT-only publisher, never the API reader identity."""
    return psycopg.connect(service='summary_publisher',connect_timeout=10,autocommit=True,
        options='-c statement_timeout=20000')


def refresh(asset: str) -> str:
    """Capture once, compose that snapshot and publish all derived fields atomically."""
    rows=api.query_inputs(asset)
    if len(rows)!=1:return 'input_unavailable'
    with writer() as db:return publications.publish(db,rows[0])


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers',type=int,default=4)
    parser.add_argument('--assets-stdin',action='store_true',help='Read private UUID list from stdin instead of the complete catalog')
    args=parser.parse_args()
    if not 1<=args.workers<=16:parser.error('workers must be between 1 and 16')
    logging.basicConfig(level=logging.INFO,format='%(message)s')
    started=datetime.now(timezone.utc);clock=time.monotonic();run=str(uuid4())
    assets=([str(UUID(value)) for value in json.load(sys.stdin)] if args.assets_stdin
            else [r['asset'] for r in api.query_catalog('all',None)])
    assets=list(dict.fromkeys(assets));counts=Counter()
    LOGGER.info(json.dumps({'event':'publication_started','run':run,'assets':len(assets),'workers':args.workers}))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures=[pool.submit(refresh,asset) for asset in assets]
        for number,future in enumerate(as_completed(futures),1):
            try:counts[future.result()]+=1
            except Exception as error:
                counts['failed']+=1
                LOGGER.warning(json.dumps({'event':'publication_error','error_type':type(error).__name__}))
            if number%25==0 or number==len(assets):
                LOGGER.info(json.dumps({'event':'publication_progress','done':number,'total':len(assets),'counts':dict(counts)}))
    report={'run':run,'composer_version':publications.COMPOSER_VERSION,'started_at':started.isoformat(),
        'finished_at':datetime.now(timezone.utc).isoformat(),'seconds':round(time.monotonic()-clock,3),
        'assets':len(assets),'counts':dict(counts),'scope':'selected' if args.assets_stdin else 'catalog'}
    with writer() as db:
        db.execute('INSERT INTO video_summary_publications.runs(run,report) VALUES (%s,%s::jsonb)',(run,json.dumps(report)))
    LOGGER.info(json.dumps({'event':'publication_finished',**report}))
    raise SystemExit(1 if counts['failed'] else 0)


if __name__=='__main__':main()
