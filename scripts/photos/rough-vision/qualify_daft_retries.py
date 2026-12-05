"""Prove installed Daft retries transient UDF failures without a custom loop.

Uses only private fixture files; no models, network, queue, or database calls.
"""
import argparse
import inspect
import json
from pathlib import Path
import time

import daft
from rollout_contract import encoded
from rollout_io import pin, seal


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    root = str(args.output.resolve())
    seal(args.output/'producer.py',Path(__file__).read_bytes())

    @daft.func(return_dtype=daft.DataType.int64(),max_retries=2,on_error='raise',use_process=False)
    def transient(value: int) -> int:
        path = Path(root)
        attempt = len(list(path.glob('attempt-*.json'))) + 1
        seal(path/f'attempt-{attempt}.json',encoded({'attempt':attempt,'input':value}))
        if attempt < 3:
            raise RuntimeError('controlled_transient_fixture')
        return value * 2

    begin = time.monotonic()
    frame = daft.from_pylist([{'value':21}])
    rows = frame.select(transient(frame['value']).alias('result')).to_arrow().to_pylist()
    attempts = [json.loads(p.read_bytes()) for p in sorted(args.output.glob('attempt-*.json'))]
    if rows != [{'result':42}] or len(attempts) != 3:
        raise AssertionError('daft_retry_fixture')
    result = {'daft_version':daft.__version__,'func_signature':str(inspect.signature(daft.func)),
              'rows':rows,'attempts':attempts,'seconds':time.monotonic()-begin,
              'producer_sha256':pin(args.output/'producer.py'),'custom_retry_loop':False,
              'provider_calls':0,'database_calls':0,'checkpoint_api_present':hasattr(daft,'CheckpointStore')}
    seal(args.output/'receipt.json',encoded(result))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
