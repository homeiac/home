"""Install the existing textfile/timer design for one authorized backfill observer."""
import argparse
import hashlib
import json
from pathlib import Path
from enrichment_client import remote
from enrichment_repository import digest,encoded
from install_enrichment_monitor import INSTALL as HEALTH_INSTALL
from rollout_io import seal

INSTALL=(HEALTH_INSTALL
    .replace("p=json.load(sys.stdin)","p=json.load(sys.stdin);os.umask(0o077)")
    .replace('enrichment-health','video-backfill-health')
    .replace('video_enrichment_health.prom','video_backfill.prom')
    .replace("str(root/'monitor_enrichment.py'),'--output'",
             "str(root/'monitor_video_backfill.py'),'--config',str(root/'backfill-config.json'),'--output'")
    .replace("unit='video-video-backfill-health'","unit='video-backfill-health'")
    .replace("unit='video-backfill-health'", "if not json.loads(probe.stdout)['up']:raise ValueError('backfill_observer_probe_failed')\nunit='video-backfill-health'")
    .replace('Read-only video enrichment health check','Read-only video backfill progress')
    .replace('Check video enrichment health every 30 seconds','Read video backfill progress every 30 seconds'))


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deployment',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--fleet',type=Path,help='Registered distributed backfill fleet.json')
    args=parser.parse_args();plan=json.loads((args.deployment/'worker-plan.json').read_bytes())
    config={'profile':plan['profile'],'output':plan['output'],
            'manifest':plan['backfill_manifest'],'backend':plan['physical_host']}
    if args.fleet:
        fleet=json.loads(args.fleet.read_bytes())
        if fleet['profile']!=plan['profile']:raise ValueError('fleet_profile_mismatch')
        config['backends']=sorted({w['host'] for w in fleet['workers']})
    if not config['profile'].startswith('general-gps-backfill-') or not config['output'].startswith('/state/rough-general/attempts/backfill-'):
        raise ValueError('backfill_plan_required')
    files={n:Path(__file__).with_name(n).read_text() for n in
           ('monitor_video_backfill.py','enrichment_server.py','enrichment_repository.py')}
    files['backfill-config.json']=encoded(config).decode()
    hashes={n:hashlib.sha256(v.encode()).hexdigest() for n,v in files.items()}
    result=remote('pumped-piglet',INSTALL,{'files':files,'hashes':hashes,
        'revision':digest(hashes),'server_python':plan['config']['server_python']})
    seal(args.output,encoded(result))
    print(json.dumps({'revision':result['revision'],'probe':result['probe'],
        'protected_services_unchanged':result['before']==result['after'],'timer':result['timer']}))


if __name__=='__main__':main()
