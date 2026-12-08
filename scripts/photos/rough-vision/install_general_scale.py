"""Install an immutable general adapter, with optional saved-source admission."""
import argparse
import json
from pathlib import Path

from enrichment_client import INSTALL, Client, remote
from enrichment_repository import encoded, digest
from rollout_io import seal

FILES=('general_scale_server.py','general_scale_contract.py','general_scale_queue.py','general_scale_views.py',
       'general_summary_revision.py',
       'general_scale_telemetry.py','general_native_packet.py','general_location_context.py','enrichment_repository.py','enrichment_server.py','enrichment_stages.py',
       'general_contract.py','rollout_contract.py','rollout_io.py','rollout_telemetry.py','subscription_adapter.py',
       'identity_backfill.py')


def main() -> None:
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--admit',action='store_true')
    parser.add_argument('--incremental-summaries', action='store_true',
                        help='Enable incremental summary revisions in this staged server release')
    args=parser.parse_args();plan=json.loads(args.plan.read_bytes())
    config=plan['server_config']
    if args.incremental_summaries:
        config = {**config, 'incremental_summaries': True}
    files={name:Path(__file__).with_name(name).read_text() for name in FILES}
    for name,value in files.items():
        compile(value,name,'exec');seal(args.output/name,value.encode())
    files['general-config.json']=encoded(config).decode()
    release=remote('pumped-piglet',INSTALL,{'files':files,'digest':digest(files)})
    release['entrypoint']='general_scale_server.py'
    if config.get('incremental_summaries'):
        release['incremental_summaries'] = True
    seal(args.output/'release.json',encoded(release))
    if args.admit:
        with Client(plan['transport_config'],release) as client:
            seal(args.output/'session.json',encoded(client.ready))
            for asset in config['saved_sources']:
                result=client.call('admit_saved',asset=asset)
                seal(args.output/(asset+'.admission.json'),encoded(result))
            seal(args.output/'trace-delivery.json',encoded(client.call('flush_traces')))
    print(json.dumps({'release':release,'admitted':list(config['saved_sources']) if args.admit else []}))


if __name__=='__main__':main()
