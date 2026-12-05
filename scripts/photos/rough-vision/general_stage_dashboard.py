"""Plain-English finite evaluation overview plus explicit baseline and enrichment steps."""
import copy
from rough_dashboard import panels as existing_panels,DS

ROW='General video thin slice · 4 saved examples'
DETAIL='/d/household-video-daft?var-general_case=case-3'
LABELS='job="proxmox-node-exporter",instance="pumped-piglet",scope="general-stages-four-videos"'
def metric(name,extra=''):
    return 'household_general_thin_'+name+'{'+LABELS+(','+extra if extra else '')+'}'

def panels(y=0,detail=False):
    result,_=existing_panels(y,detail=detail)
    for p in result:p['id']+=100
    result[0]['title']=ROW
    stamp='max('+metric('observed_timestamp_seconds')+')';gate=f' and on() (({stamp}) > time()-90 and ({stamp}) <= time()+5)'
    done='sum('+metric('sources','state="complete"')+')'+gate
    pending='sum('+metric('sources','state="pending"')+')'+gate
    failed='sum('+metric('sources','state="withheld"')+')'+gate
    notes='Closed four-video test, separate from the 633-video cricket campaign. Existing descriptions, frames, poses, tracks, transcripts, locations and face links are reused. New work gathers their context, decides whether approved extra details fill gaps, and saves those details alongside the general results. No new model calls. Scores remain uncertain model estimates; face links are candidates. General scaling is off.'
    queries=[done,pending,'100*('+done+')/(max('+metric('scope')+'))',failed,'vector(0) unless vector(0)',
             'time()-max('+metric('last_progress_timestamp_seconds')+')'+gate]
    for p,query in zip(result[1:7],queries):
        p['targets'][0]['expr']=query;p['description']=notes;p['links'][0]['url']=DETAIL
    result[5]['fieldConfig']['defaults']['noValue']='Closed test'
    for p,name in zip(result[7:9],('results_per_minute','results')):
        p['targets'][0]['expr']='sum by(backend)('+metric(name)+')'+gate;p['description']=notes+' Zero rate means this finite test has finished, not that a production queue has stalled.'
    if detail:
        graph=result[9];graph['title']='How the video is enriched'
        graph['description']='Logical pipeline with saved-result status for the selected example. Body positions, person tracking, short clips and MMAction2 action modeling stay explicit. Context includes the information used by the original saved description. The new run rechecks that context; it does not rerun earlier stages.'
        graph['targets'][0]['expr']=metric('node','case=~"$general_case"')+gate;graph['targets'][1]['expr']=metric('edge','case=~"$general_case"')+gate
        for transform in graph['transformations'][1:]:
            transform['options']['excludeByName'].update({'scope':True,'case':True,'trace_id':True})
        waterfall=result[10];waterfall['title']='What ran and how long it took'
        waterfall['targets'][0]['query']='$general_trace';waterfall['description']='Actual new context, decision, saved-specialist reuse and publication operations. The root links to the earlier generic-description trace. Reused poses/tracks/actions have no invented inference spans. Provider-internal timing remains unknown.'
        waterfall['links'][0]['url']=waterfall['links'][0]['url'].replace('${rough_trace_id}','${general_trace}')
        result[11]['title']='Where it runs and what this test covers'
        result[11]['options']['content']=notes+'\n\n**Find body positions:** pose estimation. **Follow each person:** multi-person tracking. **Make short clips:** baseline windows, including short cut fragments. **Identify actions:** MMAction2 temporal modeling; unavailable where no qualified saved labels exist. Unknown actions do not block a useful general description.\n\n**Extra details:** current policy fills missing batter/bowler role candidates using compatible reviewed cricket evidence. It does not run an unregistered specialist. Saved specialist observations cover their own timestamps, not an entire clip. The general result is saved independently.'
        result[11]['options']['content']+='\n\n**Mac:** Daft stages, reading saved inputs, context and routing. **Piglet:** source checks, PostgreSQL and saving results. **still-fawn:** Tempo trace storage, not credited with enrichment. Grafana currently runs on Piglet. The backend charts count each completed video once for the combined Mac → Piglet path, not once per host. Earlier legend names identify software only; they do not establish a physical host.'
    return result,40 if detail else 12

def add(dashboard,detail=False):
    if detail:
        new,height=panels(detail=True)
        for p in dashboard['panels']:p['gridPos']['y']+=height
        dashboard['panels']=new+dashboard['panels']
    else:
        y=max(p['gridPos']['y']+p['gridPos']['h'] for p in dashboard['panels']);new,_=panels(y);dashboard['panels']+=new
    variables=dashboard.setdefault('templating',{}).setdefault('list',[])
    variables.append({'name':'general_case','label':'Thin-slice example','type':'custom','query':'Landscape : case-1, Food walk : case-2, Cricket : case-3, Performance : case-4',
        'current':{'text':'Cricket','value':'case-3'},'options':[]})
    if detail:
        variables.append({'name':'general_trace','label':'Thin-slice trace','type':'query','datasource':DS,'refresh':1,
            'query':{'query':'label_values('+metric('node','case=~"$general_case"')+', trace_id)','refId':'generaltrace'},'options':[]})
    return dashboard
