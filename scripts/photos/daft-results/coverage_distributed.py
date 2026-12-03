"""Run a real Daft/PG coverage query and record its physical executor hosts."""
import json
import os
import socket
import sys
import time


def main():
    sys.path.insert(0, '/bundle')
    import daft
    from daft.catalog import Catalog
    import psycopg
    import ray
    from pg_results import connection

    with psycopg.connect(connection(True)) as db:
        row = db.execute('SELECT digest,completed_videos FROM household_video_coverage.runs ORDER BY observed DESC,digest DESC LIMIT 1').fetchone()
    if row is None:
        raise ValueError('coverage_not_published')
    pin, expected = row
    ray.init(address=os.environ['RAY_ADDRESS'])
    daft.set_runner_ray()

    @daft.func(return_dtype=daft.DataType.string())
    def executor(asset: str) -> str:
        import socket
        return socket.gethostname()

    catalog = Catalog.from_postgres(connection(True), extensions=[])
    table = catalog.get_table('household_video_coverage.videos').read()
    data = table.where(table['run_digest'] == pin).select('asset', 'frames', 'joints', 'actions').into_partitions(16)
    data = data.with_column('executor', executor(data['asset']))
    rows = data.groupby('executor', 'frames', 'joints', 'actions').agg(daft.col('asset').count().alias('videos')).to_arrow().to_pylist()
    if sum(r['videos'] for r in rows) != expected:
        raise ValueError('distributed_coverage_count_mismatch')
    result = {'observed': time.time(), 'run_digest': pin, 'completed_videos': expected,
              'daft': daft.__version__, 'ray': ray.__version__, 'driver': socket.gethostname(),
              'physical_executors': sorted({r['executor'] for r in rows}), 'groups': rows,
              'model_calls': 0, 'video_decodes': 0, 'gpu_requested': False}
    print('COVERAGE_DAFT_RESULT=' + json.dumps(result, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
