"""Generate the Grafana health view for rough queues without changing workers."""
import json
from pathlib import Path
import yaml

DS={'type':'prometheus','uid':'prometheus'}
BASE='job="proxmox-node-exporter",instance="pumped-piglet"'
STAMP=f'max(video_enrichment_health_observed_timestamp_seconds{{{BASE}}})'
GATE=f' and on() (({STAMP}) > time()-120 and ({STAMP}) <= time()+5 and max(video_enrichment_health_up{{{BASE}}}) == 1)'

def metric(name,extra=''):
    return 'video_enrichment_health_'+name+'{'+BASE+',profile=~"$profile"'+(','+extra if extra else '')+'}'

def dashboard():
    panels=[]
    def panel(title,expr,x,y,w=8,h=4,kind='stat',unit='short',legend=''):
        p={'id':len(panels)+1,'title':title,'type':kind,'datasource':DS,
           'gridPos':{'x':x,'y':y,'w':w,'h':h},
           'targets':[{'refId':'A','expr':expr,'instant':kind!='timeseries','range':kind=='timeseries','legendFormat':legend}],
           'fieldConfig':{'defaults':{'unit':unit,'noValue':'Unknown'},'overrides':[]},
           'options':{'reduceOptions':{'calcs':['lastNotNull'],'values':False},'colorMode':'value','graphMode':'none'}}
        if kind=='timeseries':p['options']={'legend':{'displayMode':'table','placement':'bottom'},'tooltip':{'mode':'multi'}}
        panels.append(p);return p
    for i,(title,expr,unit) in enumerate([
        ('Health check age','time()-'+STAMP,'s'),
        ('Tasks needing attention','sum('+metric('tasks','state=~"failed|withheld|reconciliation_required"')+')'+GATE,'short'),
        ('Expired worker claims','sum('+metric('expired_claims')+')'+GATE,'short'),
        ('Whole videos saved','sum('+metric('videos','state="complete"')+')'+GATE,'short'),
        ('Tasks waiting or running','sum('+metric('tasks','state=~"pending|running"')+')'+GATE,'short'),
        ('Time since a task was saved','time()-max('+metric('last_progress_timestamp_seconds')+')'+GATE,'s')]):
        panel(title,expr,(i%3)*8,(i//3)*4,unit=unit)
    panel('Task states by stage','sum by (profile,stage,state) ('+metric('tasks')+')'+GATE,0,15,24,8,'timeseries',legend='{{profile}} / {{stage}} / {{state}}')
    host_series = [
        ('Live task claims', metric('owned_tasks')),
        ('Videos using saved Mac poses', metric('videos_using_mac_pose')),
        ('Clips with evidence rendered', metric('still_fawn_clips_rendered')),
    ]
    host_query = ' or '.join(
        f'label_replace(sum by (physical_host) ({series}), "work", "{name}", "physical_host", ".+")'
        for name, series in host_series
    )
    hosts = panel('Worker hosts and contributions', '('+host_query+')'+GATE,0,8,24,7,'table')
    hosts['description'] = ('Live claims show where tasks are running. Saved Mac poses count each video once '
                            'per selected profile once a chunk using those poses has been saved. '
                            'The Still-Fawn row counts saved clip evidence.')
    hosts['targets'][0].update(format='table')
    hosts['options'] = {'showHeader':True,'sortBy':[{'displayName':'Host','desc':False}]}
    hosts['transformations'] = [{'id':'organize','options':{
        'excludeByName':{'Time':True},
        'indexByName':{'physical_host':0,'work':1,'Value':2},
        'renameByName':{'physical_host':'Host','work':'Work','Value':'Count'},
    }}]
    panels.append({'id':9,'type':'alertlist','title':'Video alerts','gridPos':{'x':0,'y':23,'w':24,'h':8},
        'options':{'alertName':'VideoEnrichment','dashboardAlerts':False,'maxItems':20,'sortOrder':1,
                   'stateFilter':{'firing':True,'pending':True,'noData':True,'error':True,'normal':False},'viewMode':'list'}})
    panels.append({'id':10,'type':'text','title':'How to use this view','gridPos':{'x':0,'y':31,'w':24,'h':6},
        'options':{'mode':'markdown','content':
        'Piglet checks the durable queue every 30 seconds. Alerts use the existing Alertmanager notification route. '
        'A held task needs inspection; it is never automatically sent to the model again. Saved sibling results remain usable.\n\n'
        '**Tasks are not videos or processes.** A task may prepare a source, describe a chunk/actor batch, or summarize a video. '
        'Host names come from saved execution facts; `unknown` means no host receipt is available. '
        'Historical failures remain visible until explicitly resolved. Different profiles have separate counts.\n\n'
        'The private operator report on Piglet is `/var/lib/household-video/coordinator-v1/enrichment-health/current.json`. '
        'It contains task, video, owner, error and available trace references. Media, names and captions are excluded from metrics. '
        '[Open the pipeline and trace view](/d/household-video-daft).'}})
    return {'uid':'video-enrichment-health','title':'Video enrichment health','schemaVersion':39,'version':2,'refresh':'30s',
        'tags':['video','rough-indexing','health'],'time':{'from':'now-3h','to':'now'},'panels':panels,
        'templating':{'list':[{'name':'profile','label':'Workload profile','type':'query','datasource':DS,'refresh':1,
           'query':{'query':'label_values(video_enrichment_health_tasks, profile)','refId':'profiles'},
           'multi':True,'includeAll':True,'allValue':'.*','current':{'text':'All','value':'$__all'},'options':[]}]}}

def main():
    target=Path(__file__).resolve().parents[3]/'gitops/clusters/homelab/apps/photo-enrichment/enrichment-health-dashboard.yaml'
    obj={'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'video-enrichment-health-dashboard','namespace':'monitoring',
        'labels':{'grafana_dashboard':'1'}},'data':{'video-enrichment-health.json':json.dumps(dashboard(),sort_keys=True)}}
    target.write_text(yaml.safe_dump(obj,sort_keys=False,width=120))
    print(target)

if __name__=='__main__':main()
