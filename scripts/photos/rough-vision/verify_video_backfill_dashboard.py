"""Verify served Grafana panels and real instant/range Prometheus responses."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import time
from generate_video_backfill_dashboard import UID,dashboard
from monitor_video_backfill import atomic


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--profile',required=True)
    parser.add_argument('--require-numeric-eta',action='store_true')
    args=parser.parse_args();repo=Path(__file__).resolve().parents[3]
    spec=importlib.util.spec_from_file_location('reader',repo/'scripts/knowledge-index/read-workload-dashboard.py')
    reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
    code=('import contextlib,io,json\nout=io.StringIO();ns={}\n'
          'with contextlib.redirect_stdout(out):exec('+repr(reader.READ)+',ns)\n'
          'result=json.loads(out.getvalue());result["dashboard"]=ns["dashboard"]\n'
          'result["provisioned"]=ns["served"]["meta"]["provisioned"]\n'
          'for panel in result["panels"]:\n'
          ' if panel["type"]!="timeseries":continue\n'
          ' for target in panel["targets"]:\n'
          '  params={"query":target["expr"],"start":ns["cutoff"]-900,"end":ns["cutoff"],"step":30}\n'
          '  data=ns["get"]("/api/datasources/proxy/uid/prometheus/api/v1/query_range?"+ns["urllib"].parse.urlencode(params))\n'
          '  if data["status"]!="success":raise ValueError("range_query_failed")\n'
          '  target["history"]=data["data"]["result"]\n'
          'print(json.dumps(result))')
    expected=dashboard();ids=[p['id'] for p in expected['panels'] if p.get('targets')]
    cmd=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','monitoring',
         'exec','-i','deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard',
         '--','python','-c',code]
    run=subprocess.run(cmd,input=json.dumps([UID,ids,{'profile':args.profile},time.time()]),
                       capture_output=True,text=True,timeout=120)
    atomic(args.output/'execution.json',json.dumps({'exit':run.returncode,'stderr':run.stderr}).encode())
    if run.returncode:raise RuntimeError('served_dashboard_read_failed: '+run.stderr[-400:])
    value=json.loads(run.stdout);atomic(args.output/'readback.json',json.dumps(value,indent=2).encode())
    if not value['provisioned'] or any(value['dashboard'][k]!=expected[k] for k in ('uid','title','panels')):
        raise ValueError('served_dashboard_revision_mismatch')
    if args.require_numeric_eta:
        eta=next(p for p in value['panels'] if p['title']=='Backfill ETA')
        values=[float(s['value'][1]) for t in eta['targets'] for s in t['series']]
        if len(values)!=1 or not math.isfinite(values[0]) or values[0]<0:
            raise ValueError('numeric_eta_required')
    for panel in value['panels']:
        for target in panel['targets']:
            if not target['series']:raise ValueError('missing_live_data: '+panel['title'])
            if panel['type']=='timeseries' and not any(len(s['values'])>=2 for s in target['history']):
                raise ValueError('insufficient_line_history: '+panel['title'])
    summary={'uid':UID,'provisioned':True,'observed':value['cutoff_seconds'],
        'exact_panels_verified':len(value['panels']),
        'panels':[{'title':p['title'],'values':[s['value'][1] for t in p['targets'] for s in t['series']],
            'history_points':sum(len(s['values']) for t in p['targets'] for s in t.get('history',[]))} for p in value['panels']],
        'rendered_verified':False}
    atomic(args.output/'summary.json',json.dumps(summary,indent=2).encode())
    print(json.dumps(summary))


if __name__=='__main__':main()
