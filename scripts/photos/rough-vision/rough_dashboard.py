"""Shared executive row and native Grafana pipeline/trace drill-down."""
import json
from urllib.parse import quote
from generate_health_dashboard import BASE as HEALTH_BASE, GATE as HEALTH_GATE

ROW='Cricket rough enrichment · 633 videos'
DETAIL='/d/household-video-daft/video-processing-progress'
DS={'type':'prometheus','uid':'prometheus'}
SELECT='job="proxmox-node-exporter",instance="pumped-piglet",profile=~"$rough_profile"'

def metric(name,extra=''):
    return 'household_rough_'+name+'{'+SELECT+(','+extra if extra else '')+'}'

def panels(y=0,detail=False):
    stamp='max('+metric('observed_timestamp_seconds')+')';gate=f' and on() (({stamp}) > time()-90 and ({stamp}) <= time()+5)'
    def states(pattern):return 'sum('+metric('sources','state=~"'+pattern+'"')+')'+gate
    done=states('complete');pending=states('pending|running');bad=states('blocked|failed|partial|superseded')
    scope='max('+metric('scope')+')'+gate
    detailstamp='max('+metric('detail_observed_timestamp_seconds')+')'
    detailgate=f' and on() (({detailstamp}) > time()-90 and ({detailstamp}) <= time()+5)'
    rates='sum('+metric('source_results_per_minute')+')'+gate+detailgate
    totals='sum by (physical_host) (video_enrichment_health_videos_saved_by_host{'+HEALTH_BASE+',rough_profile=~"$rough_profile"})'+HEALTH_GATE
    notes='Frozen 633-video album. Counts are unique rough candidate video sets, not accepted actions, claims or model calls. Missing custody remains blocked. Confidence is an uncalibrated model self-assessment. Sparse retained source evidence; no whole-video clarity claim. Piglet owns tasks and retries; Mac MPS fills pose gaps; ChatGPT Luna enriches clips. Compatible reuse is separately reported; no reuse credit is currently claimed.'
    result=[{'id':24000,'type':'row','title':ROW,'collapsed':False,'gridPos':{'x':0,'y':y,'w':24,'h':1},'panels':[]}]
    queries=[f'60*({pending})/(sum({rates}) > 0)',done,pending,f'100*({done})/({scope})',bad,
        'time()-max('+metric('last_progress_timestamp_seconds')+')'+gate]
    titles=['Time to drain queue','Items complete or reused','Items queued / running','Stage completion','Failed or withheld','Last durable progress']
    units=['s','short','short','percent','short','s']
    for i,(query,title,unit) in enumerate(zip(queries,titles,units)):
        result.append({'id':24001+i,'type':'stat','title':title,'datasource':DS,'gridPos':{'x':i*4,'y':y+1,'w':4,'h':4},
            'description':notes+(' ETA is unavailable without fresh measured source completions; blocked work is not assigned an invented finish time.' if i==0 else ''),
            'targets':[{'refId':'A','expr':query,'instant':True,'range':False}],
            'fieldConfig':{'defaults':{'unit':unit,'decimals':1 if i==3 else 0,'noValue':'Unavailable','color':{'mode':'fixed','fixedColor':'blue'}},'overrides':[]},
            'options':{'reduceOptions':{'calcs':['lastNotNull'],'values':False},'graphMode':'none','colorMode':'value'},
            'links':[{'title':'Video Processing dashboard','url':DETAIL,'targetBlank':False}]})
    chart_titles = (('Videos saved per minute', 'Total videos saved by host') if detail else
                    ('Results saved per minute by backend · videos','Results saved by backend'))
    for i,(title,query,unit) in enumerate(zip(chart_titles, (rates,totals), ('suffix: videos/min','suffix: videos'))):
        result.append({'id':24007+i,'type':'timeseries','title':title,'datasource':DS,'gridPos':{'x':i*12,'y':y+5,'w':12,'h':7},
            'description':notes+(' Each video is credited once to the host of its saved final summary.'
                                 if i else ' Whole videos only.'),
            'targets':[{'refId':'A','expr':query,'legendFormat':'{{physical_host}}' if i else 'Videos saved to the index','range':True}],
            'fieldConfig':{'defaults':{'unit':unit,'noValue':'Unavailable','custom':{'spanNulls':False}},'overrides':[]},
            'options':{'legend':{'displayMode':'table','placement':'bottom'},'tooltip':{'mode':'multi'}}})
    h=12
    if detail:
        result += [
          {'id':24009,'type':'nodeGraph','title':'Pipeline · declared dependencies','datasource':DS,
           'gridPos':{'x':0,'y':y+12,'w':10,'h':24},'description':'Stage topology from the selected processing contract. These edges are declared dependencies; execution, skips, reuse and errors must be read in the selected trace. Worker/service names are attributes, not pipeline nodes.',
           'targets':[{'refId':'nodes','expr':metric('pipeline_node'),'instant':True,'format':'table'},
                      {'refId':'edges','expr':metric('pipeline_edge'),'instant':True,'format':'table'}],
           'transformations':[{'id':'convertFieldType','filter':{'id':'byRefId','options':'nodes'},'options':{'conversions':[{'targetField':f,'destinationType':'number'} for f in ('fixedX','fixedY','nodeRadius')]}}]+[{'id':'organize','filter':{'id':'byRefId','options':ref},'options':{'excludeByName':{'Time':True,'Value':True,'Value #'+ref:True,'__name__':True,'job':True,'instance':True,'profile':True},'indexByName':{},'renameByName':{}}} for ref in ('nodes','edges')],
           'options':{'nodes':{'mainStatUnit':'none'},'edges':{'mainStatUnit':'none'}}},
          {'id':24010,'type':'traces','title':'Selected pipeline execution · nested waterfall','datasource':{'type':'tempo','uid':'photo-tempo'},
           'gridPos':{'x':10,'y':y+12,'w':14,'h':24},'description':'Actual SDK spans for the selected trace ID. Expand stage children. Parallel/overlapping durations are not additive. Missing remote provider queue and GPU timing remains unknown. Default trace is the first committed source preparation with asynchronous clip enrichment; video-summary coverage remains explicit.',
           'targets':[{'refId':'A','queryType':'traceql','query':'$rough_trace_id','datasource':{'type':'tempo','uid':'photo-tempo'}}],
           'options':{},'links':[{'title':'Open full trace in Explore','url':'/explore?left='+quote(json.dumps({'datasource':'photo-tempo','queries':[{'refId':'A','queryType':'traceql','query':'$rough_trace_id'}],'range':{'from':'now-24h','to':'now'}})).replace('%24rough_trace_id','${rough_trace_id}'),'targetBlank':False}]},
          {'id':24011,'type':'text','title':'Scope, confidence and tracing coverage','gridPos':{'x':0,'y':y+36,'w':24,'h':4},
           'options':{'mode':'markdown','content':notes+'\n\n**Left:** pipeline stages and declared dependencies. **Right:** actual execution selected by Trace ID. Stage and intra-stage operations share a timeline. Asynchronous children may outlive their scheduling span. Click a span for worker/backend and error attributes. Missing stages remain coverage gaps. Trace-to-logs is not yet verified for this workload.'}}]
        result[-1]['options']['content']+='\n\n**Execution hosts:** Mac runs Daft, tracking and MPS pose work, and submits enrichment requests. Piglet owns the queue and PostgreSQL saves. ChatGPT Luna runs at the external provider. Still-Fawn hosts Tempo trace storage. The saved-video charts count each completed video once. See the live host chart above for separate worker assignments.'
        h=40
    return result,h

def add(dashboard,detail=False,trace_details=True):
    if detail:
        new,height=panels(detail=True)
        if not trace_details:
            new,height=new[:9],12
        for p in dashboard['panels']:p['gridPos']['y']+=height
        dashboard['panels']=new+dashboard['panels']
    else:
        y=max(p['gridPos']['y']+p['gridPos']['h'] for p in dashboard['panels'])
        new,_=panels(y=y);dashboard['panels']+=new
    variables=dashboard.setdefault('templating',{}).setdefault('list',[])
    variables.append({'name':'rough_profile','label':'Rough profile','type':'query','datasource':DS,
        'query':{'query':'label_values(household_rough_scope, profile)','refId':'profile'},'refresh':1,'includeAll':False,
        'current':{'text':'07b6e28b7469a73e','value':'07b6e28b7469a73e'},'options':[]})
    if detail and trace_details:variables.append({'name':'rough_trace_id','label':'Pipeline trace ID','type':'textbox','query':'05d938ccc27768ab0a7696bdbea647e7',
        'current':{'text':'05d938ccc27768ab0a7696bdbea647e7','value':'05d938ccc27768ab0a7696bdbea647e7'},'options':[]})
    return dashboard
