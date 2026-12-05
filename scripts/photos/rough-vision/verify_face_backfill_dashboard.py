"""Verify Grafana's retained-frame backfill cards and backend line history."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import time


def main() -> None:
    """Read provisioned panels and actual Prometheus results through Grafana."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-eta', action='store_true')
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[2]/'knowledge-index/read-workload-dashboard.py'
    spec = importlib.util.spec_from_file_location('dashboard_reader',path)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    code = (
        'import contextlib,io,json\n'
        'stdout=io.StringIO()\n'
        'with contextlib.redirect_stdout(stdout):\n'
        ' exec('+repr(reader.READ)+')\n'
        'readback=json.loads(stdout.getvalue())\n'
        'readback["provisioned"]=served["meta"]["provisioned"]\n'
        'readback["eta_grid"]=next(p["gridPos"] for p in dashboard["panels"] if p["id"]==2)\n'
        'for panel in readback["panels"]:\n'
        ' if panel["type"]!="timeseries": continue\n'
        ' for target in panel["targets"]:\n'
        '  params={"query":target["expr"],"start":cutoff-900,"end":cutoff,"step":15}\n'
        '  series=get("/api/datasources/proxy/uid/prometheus/api/v1/query_range?"+urllib.parse.urlencode(params))\n'
        '  target["points"]=sum(len(s["values"]) for s in series["data"]["result"])\n'
        'print(json.dumps(readback))\n'
    )
    result = subprocess.run(
        ['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','monitoring','exec','-i',
         'deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',code],
        input=json.dumps(['video-face-backfill',list(range(2,10)),{},time.time()]),
        capture_output=True,text=True,check=True,timeout=90,
    )
    overview = json.loads(result.stdout)
    if not overview['provisioned'] or overview['eta_grid']['x'] != 0 or overview['eta_grid']['y'] != 1:
        raise ValueError('face_eta_top_left_provisioning_required')
    panels = {}
    for panel in overview['panels']:
        target = panel['targets'][0]
        panels[panel['id']] = {'title':panel['title'],
                               'values':[float(series['value'][1]) for series in target['series']],
                               'history_points':target.get('points'),
                               'bridge_series':sum(len(t['series']) for t in panel['targets'][1:])}
    if any(not panels[panel]['values'] for panel in (3,4,5,6,7,9)) or panels[9]['history_points'] < 2:
        raise ValueError('missing_live_coverage_or_saved_history')
    if args.require_eta and (not panels[2]['values'] or panels[8]['history_points'] < 2):
        raise ValueError('eta_or_rate_history_not_ready')
    print(json.dumps({'uid':overview['uid'],'provisioned':True,'panels':panels},indent=2))


if __name__ == '__main__':
    main()
