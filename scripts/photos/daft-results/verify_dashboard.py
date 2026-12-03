"""Validate dashboard API shape or read its actual served Prometheus queries."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time
import yaml
from check_api import kubectl_command

def main() -> None:
    """Reuse the repository's served-dashboard reader and in-pod credentials."""
    parser=argparse.ArgumentParser()
    parser.add_argument('--dry-run',action='store_true')
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[3]
    env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
    if args.dry_run:
        resource=yaml.safe_load((root/'gitops/clusters/homelab/apps/photo-enrichment/daft-dashboard.yaml').read_text())
        resource['metadata']['name']+='-validation'
        target=Path(__file__).parent/'private/dashboard-validation.yaml'
        target.write_text(yaml.safe_dump(resource,sort_keys=False))
        subprocess.run(kubectl_command()+['--request-timeout=15s','create','--dry-run=server','-f',str(target)],env=env,check=True,timeout=25)
        return
    source=root/'scripts/knowledge-index/read-workload-dashboard.py'
    spec=importlib.util.spec_from_file_location('dashboard_reader',source)
    reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
    p=subprocess.run(kubectl_command()+['--request-timeout=15s','-n','monitoring','exec','-i','deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',reader.READ],env=env,input=json.dumps(['household-video-daft',list(range(2,26)),{'__range':'24h','__range_s':'86400'},time.time()]),capture_output=True,text=True,timeout=50)
    if p.returncode:raise SystemExit(p.stderr)
    data=json.loads(p.stdout)
    (Path(__file__).parent/'private/dashboard-served.json').write_text(json.dumps(data,indent=2))
    print(json.dumps(data))

if __name__=='__main__':main()
