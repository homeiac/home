"""Generate a simple video progress view with Daft OTel execution."""
import json
from pathlib import Path
import sys
import yaml

ROOT=Path(__file__).resolve().parents[3]

DS={'type':'prometheus','uid':'prometheus'}


def panel(identifier,title,targets,x,y,w=12,h=8,kind='timeseries',unit='short',description=''):
    result={'id':identifier,'title':title,'type':kind,'datasource':DS,
        'gridPos':{'x':x,'y':y,'w':w,'h':h},'description':description,
        'targets':[{'refId':chr(65+i),'expr':expression,'legendFormat':legend,
                    'instant':kind in ('stat','bargauge'),'range':kind=='timeseries'}
                   for i,(expression,legend) in enumerate(targets)],
        'fieldConfig':{'defaults':{'unit':unit,'decimals':0,'noValue':'Unavailable',
            'custom':{'drawStyle':'line','lineWidth':2,'fillOpacity':5,'spanNulls':False}},'overrides':[]},
        'options':{'reduceOptions':{'calcs':['lastNotNull'],'values':False},
            'orientation':'horizontal','displayMode':'basic',
            'legend':{'displayMode':'table','placement':'bottom','calcs':['lastNotNull']},
            'tooltip':{'mode':'multi'}}}
    if kind in ('bargauge','stat'):
        # Counts compare completed work; Grafana's default red-at-80 threshold
        # implies failure precisely when a backend has completed more work.
        result['fieldConfig']['defaults']['color']={'mode':'fixed','fixedColor':'blue'}
    return result


def main():
    """Render the live executive, pipeline, and cricket scope from the same data."""
    sys.path.insert(0, str(ROOT/'scripts/photos/rough-vision'))
    from library_pipeline import add as add_library
    from rough_dashboard import add as add_cricket

    dashboard = {
        'uid':'household-video-daft','title':'Video processing · progress',
        'schemaVersion':39,'version':15,'timezone':'America/Los_Angeles','refresh':'30s',
        'tags':['daft','video','rough-indexing'],'time':{'from':'now-24h','to':'now'},
        'panels':[],
        'links':[
            {'title':'Knowledge Index','type':'link','url':'/d/knowledge-index/knowledge-index'},
            {'title':'Worker alerts and troubleshooting','type':'link','url':'/d/video-enrichment-health'},
            {'title':'Look up an individual trace','type':'link','url':'/explore'},
        ],
    }
    add_cricket(dashboard,detail=True,trace_details=False)
    add_library(dashboard,panel)
    resource = {
        'apiVersion':'v1','kind':'ConfigMap',
        'metadata':{'name':'grafana-dashboard-household-video-daft','namespace':'monitoring',
                    'labels':{'grafana_dashboard':'1'},'annotations':{'grafana_folder':'Homelab'}},
        'data':{'household-video-daft.json':json.dumps(dashboard,indent=2)},
    }
    dest = ROOT/'gitops/clusters/homelab/apps/photo-enrichment/daft-dashboard.yaml'
    dest.write_text(yaml.safe_dump(resource,sort_keys=False))
    (Path(__file__).parent/'private').mkdir(exist_ok=True)
    (Path(__file__).parent/'private/dashboard.json').write_text(json.dumps(dashboard,indent=2))
    print(dest)


if __name__ == '__main__':
    main()
