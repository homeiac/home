"""Read served Grafana JSON and execute the finite row's actual Prometheus queries."""
import argparse,importlib.util,json,subprocess,sys,time
from pathlib import Path
from rollout_contract import encoded
from rollout_io import seal,pin
from general_stage_dashboard import ROW

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    repo=Path(__file__).resolve().parents[3]
    spec=importlib.util.spec_from_file_location('reader',repo/'scripts/knowledge-index/read-workload-dashboard.py');reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
    sys.path.insert(0,str(repo/'scripts/perf'));from dashboard_layout import check_layout
    code='import contextlib,io,json\nout=io.StringIO();ns={}\nwith contextlib.redirect_stdout(out):exec('+repr(reader.READ)+',ns)\nresult=json.loads(out.getvalue());result["dashboard"]=ns["dashboard"];print(json.dumps(result))'
    rows=[]
    for uid in ('household-video-daft','knowledge-index'):
        ids=list(range(24101,24110 if uid=='household-video-daft' else 24109))
        if uid=='knowledge-index':ids.append(9130)
        command=['kubectl','--kubeconfig',str(Path.home()/'kubeconfig'),'--request-timeout=20s','-n','monitoring','exec','-i','deployment/kube-prometheus-stack-grafana','-c','grafana-sc-dashboard','--','python','-c',code]
        completed=subprocess.run(command,input=json.dumps([uid,ids,{'general_case':'case-3'},time.time()]),capture_output=True,text=True,timeout=60,check=True)
        data=json.loads(completed.stdout);layout=check_layout(data['dashboard'],ROW)
        seal(args.output/(uid+'.json'),encoded(data));rows.append({'uid':uid,'version':data['version'],'layout':layout,'sha256':pin(args.output/(uid+'.json')),
            'panels':[{k:v for k,v in p.items() if k!='targets'}|{'values':[[s['value'][1] for s in t['series']] for t in p['targets']]} for p in data['panels']]})
    seal(args.output/'summary.json',encoded({'observed':time.time(),'items':rows,'rendered_verified':False}))
    print(json.dumps({'path':str(args.output/'summary.json'),'items':rows}))
