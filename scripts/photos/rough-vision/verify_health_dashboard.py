"""Verify the served health dashboard, actual queries and Prometheus alert rules."""
import argparse,importlib.util,json,subprocess,time
from pathlib import Path
from rollout_io import seal,pin
from enrichment_repository import encoded

def main():
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
 p.add_argument('--profile',help='Select one registered workload profile')
 p.add_argument('--expect-mac',action='store_true',help='Require the Mac contribution panel to return a series')
 args=p.parse_args()
 repo=Path(__file__).resolve().parents[3]
 spec=importlib.util.spec_from_file_location('reader',repo/'scripts/knowledge-index/read-workload-dashboard.py')
 reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
 code='import contextlib,io,json\nout=io.StringIO();ns={}\nwith contextlib.redirect_stdout(out):exec('+repr(reader.READ)+',ns)\nresult=json.loads(out.getvalue());result["dashboard"]=ns["dashboard"];rules=ns["get"]("/api/datasources/proxy/uid/prometheus/api/v1/rules?type=alert");result["rules"]=[r for g in rules["data"]["groups"] for r in g["rules"] if r["name"].startswith("VideoEnrichment")];print(json.dumps(result))'
 cmd=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'-n','monitoring','exec','-i','deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',code]
 variables={'profile':args.profile} if args.profile else {}
 ids=list(range(1,9))
 run=subprocess.run(cmd,input=json.dumps(['video-enrichment-health',ids,variables,time.time()]),capture_output=True,text=True,timeout=90)
 seal(args.output/'execution.json',encoded({'exit':run.returncode,'stdout':run.stdout,'stderr':run.stderr}))
 if run.returncode:raise RuntimeError('served_health_read_failed')
 result=json.loads(run.stdout);seal(args.output/'readback.json',encoded(result))
 expected={'VideoEnrichmentNeedsAttention','VideoEnrichmentClaimExpired','VideoEnrichmentNoProgress','VideoEnrichmentMonitoringUnavailable'}
 if {r['name'] for r in result['rules']}!=expected:raise ValueError('health_alert_rules_missing')
 if any(r['health']!='ok' for r in result['rules']):raise ValueError('alert_evaluation_error')
 if args.expect_mac and not any(p['title']=='Worker hosts and contributions' and
      any(s['metric'].get('physical_host')=='Mac' and s['metric'].get('work')=='Videos using saved Mac poses'
          and float(s['value'][1])>0 for t in p['targets'] for s in t['series'])
      for p in result['panels']):
  raise ValueError('mac_contribution_series_missing')
 summary={'observed':time.time(),'version':result['version'],'profile':args.profile,'sha256':pin(args.output/'readback.json'),
     'panels':[{'title':p['title'],'series':[s for t in p['targets'] for s in t['series']]} for p in result['panels']],
     'rules':[{'name':r['name'],'state':r['state'],'health':r['health']} for r in result['rules']],
     'rendered_verified':False,'notification_delivery_tested':False}
 seal(args.output/'summary.json',encoded(summary));print(json.dumps(summary))

if __name__=='__main__':main()
