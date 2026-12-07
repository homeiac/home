"""Kubernetes batch entry point for durable consolidated summary publication."""
import argparse
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from datetime import datetime,timezone
import json
import logging
import os
from pathlib import Path
import sys
import time
import traceback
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
    operation='input_capture';started=time.monotonic()
    try:
        rows=api.query_inputs(asset)
        if len(rows)!=1:return 'input_unavailable'
        operation='writer_connection';started=time.monotonic()
        with writer() as db:
            operation='publication';started=time.monotonic()
            return publications.publish(db,rows[0])
    except Exception as error:
        LOGGER.warning(json.dumps({'event':'publication_stage_error','operation':operation,
            'failed_component':failure_component(error,operation),'error_type':type(error).__name__,
            'operation_seconds':round(time.monotonic()-started,3)}))
        raise


def failure_component(error: Exception, fallback: str) -> str:
    """Classify stack locations without emitting SQL, exception text or media IDs."""
    component=fallback
    for frame,_ in traceback.walk_tb(error.__traceback__):
        module=Path(frame.f_code.co_filename).name;function=frame.f_code.co_name
        if module=='reader.py' and function=='by_video':component='pipeline_query'
        if module=='receipts.py':component='preparation_receipt'
        if module=='immich.py' and function=='gps_enrichment':component='gps_cache'
        if module=='publications.py':
            component='publication_lookup' if function in ('read','_read_revision') else 'publication_write_or_validation'
    return component


def outcomes(assets: list[str], workers: int) -> Iterator[tuple[str, str | None]]:
    """Bound live tasks and release failed Futures and their evidence tracebacks."""
    remaining = iter(assets)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        for _ in range(workers):
            try: asset = next(remaining)
            except StopIteration: break
            pending.add(pool.submit(refresh, asset))
        while pending:
            done, pending = wait(pending, return_when=FIRST_COMPLETED)
            while done:
                future = done.pop()
                try:
                    result, error_name = future.result(), None
                except Exception as error:
                    result, error_name = 'failed', type(error).__name__
                del future
                yield result, error_name
                try: asset = next(remaining)
                except StopIteration: continue
                pending.add(pool.submit(refresh, asset))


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
    for number,(result,error_name) in enumerate(outcomes(assets,args.workers),1):
        counts[result]+=1
        if error_name:
            LOGGER.warning(json.dumps({'event':'publication_error','error_type':error_name}))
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
