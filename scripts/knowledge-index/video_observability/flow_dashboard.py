"""Deterministic built-in Canvas flow over native household-video telemetry."""

import base64
import json

from .flow_metrics import NODES, PHASES, STATE_SCHEMA
from .native_routes import PREPARATION_BACKENDS

UID = 'household-video-flow'
PREFIX = 'knowledge_index_video_'
BASE = 'instance=~"$instance",scope="household_library",stage="temporal_evidence"'
WIDTH, HEIGHT = 1440, 640
PREPARATION_LANES={'mac-cpu':('Mac','Mac cache'),'still-fawn-host/cpu':('Still-fawn host','local cache')}
UPLOAD_DESTINATIONS={'still-fawn-vm108/cpu':'VM108','chief-horse-host/cpu':'Chief','fun-bedbug-ct112/cpu':'Fun','pve-vm107/cpu':'PVE'}
# Existing reporter15s + Prometheus scrape30s + configured scrape timeout10s.
REPORT_DELIVERY_SECONDS = 55
SAMPLE_DELIVERY_SECONDS = 40
NATIVE_AT_REPORT_SECONDS = 30
NAMES = {'mac-cpu': 'Mac', 'still-fawn-host/cpu': 'Still-fawn · host', 'still-fawn-vm108/cpu': 'Still-fawn · VM108',
         'chief-horse-host/cpu': 'Chief-horse', 'fun-bedbug-ct112/cpu': 'Fun-bedbug · CT112',
         'pve-vm107/cpu': 'PVE · VM107'}



def metric(name: str, labels: str = '') -> str:
    return f'{PREFIX}{name}{{{BASE}{labels}}}'


def exported(raw: str) -> str:
    """Filter each reporting identity before aggregating any displayed value."""
    stamp = metric('exporter_timestamp_seconds')
    return (f'({raw}) and on(job,instance,scope,stage) '
            f'(({stamp} >= time() - {REPORT_DELIVERY_SECONDS}) and ({stamp} <= time()) '
            f'and (timestamp({stamp}) >= time() - {SAMPLE_DELIVERY_SECONDS}) '
            f'and (timestamp({stamp}) <= time()))')


def queue_value(raw: str) -> str:
    """Queue failures cannot borrow independent reporter freshness."""
    available=metric('queue_observation_available',',reason="available"')
    return exported(f'({raw}) and on(job,instance,scope,stage) ({available} == 1)')


def observed(raw: str, component: str, node: str) -> str:
    labels = f',component="{component}",node="{node}"'
    clock = metric('flow_observed_timestamp_seconds', labels)
    available = metric('flow_observation_available', labels + ',reason="fresh"')
    report=metric('exporter_timestamp_seconds')
    capture=metric('flow_capture_timestamp_seconds',labels)
    identity='job,instance,scope,stage'
    component='job,instance,scope,stage,component,node'
    at_capture=(f'({clock} >= on({component}) ({capture} - {NATIVE_AT_REPORT_SECONDS})) '
                f'and ({clock} <= on({component}) {capture})')
    delivery=(f'({capture} >= time() - {REPORT_DELIVERY_SECONDS}) and ({capture} <= time()) '
              f'and ({capture} <= on({identity}) group_left() {report})')
    return exported(f'({raw}) and on({component}) ({at_capture}) '
                    f'and on({component}) ({delivery}) and on({component}) ({available} == 1)')


def native(raw: str, component: str, node: str) -> str:
    return f'max({observed(raw, component, node)})'


def count(component: str, node: str, kind: str) -> str:
    raw = metric('flow_items', f',component="{component}",node="{node}",kind="{kind}"')
    return native(raw, component, node)


def phase(component: str, node: str) -> str:
    labels=f',component="{component}",node="{node}",phase_schema="{STATE_SCHEMA}"'
    raw=observed(metric('flow_state_code',labels),component,node)
    # Conflicting fresh reporting identities are a fault, not an arbitrary max.
    unique=f'count(count_values("phase_code", {raw})) == 1'
    return f'max({raw}) and on() ({unique})'


def age(component: str, node: str) -> str:
    raw = metric('flow_observed_timestamp_seconds', f',component="{component}",node="{node}"')
    stamp = f'max({exported(raw)})'
    return f'(time() - {stamp}) and on() ({stamp} <= time())'


def saved_rate(node: str | None = None) -> str:
    labels = ',basis="accepted_window",window_seconds="900"'
    if node is not None:
        labels += f',backend="{node}"'
    raw = metric('saved_outputs_per_second', labels)
    available = metric('saved_output_rate_available')
    qualified = exported(f'({raw}) and on(job,instance,scope,stage) ({available} == 1)')
    return f'sum(max by(backend) ({qualified})) * 60'


def copy_snapshot(node: str, kind: str) -> str:
    """Last bound copy metadata remains an as-of snapshot, not current activity."""
    labels=f',component="preparation_bytes",node="{node}",kind="{kind}"'
    raw=metric('flow_items',labels)
    available=metric('flow_observation_available',f',component="preparation_bytes",node="{node}",reason="verified_snapshot"')
    return f'max({exported(f"({raw}) and on(job,instance,scope,stage,component,node) ({available} == 1)")})'



def physical_copy_phase() -> str:
    """Fresh controller phase, otherwise a LAST bound complete-byte proof."""
    prefix=copy_snapshot('still-fawn-host/cpu','verified_prefix_bytes')
    target=copy_snapshot('still-fawn-host/cpu','target_bytes')
    complete=f'(({prefix}) == ({target})) and on() (({target}) > 0)'
    return '('+phase('preparation_control','still-fawn-host/cpu')+') or on() (('+complete+') * 0 + 29)'



def initial_pending() -> str:
    """Display-only typed states; never numeric byte0 from a missing proof."""
    code=phase('preparation_initial','mac-cpu')
    return f'25 - ((({code}) >= 33) and on() (({code}) <= 36))'



def single_component(component: str, node: str) -> str:
    """N/A cannot borrow a complete scope from another reporting identity."""
    labels=f',component="{component}",node="{node}"'
    return 'count('+exported(metric('flow_observation_available',labels))+') == 1'


def no_initial_sources() -> str:
    """Initial lifecycle is inapplicable only with positive scope evidence."""
    sources=copy_snapshot('mac-cpu','sources');observed=copy_snapshot('mac-cpu','observed_sources')
    all_proofs='(('+sources+') > 0) and on() (('+sources+') == ('+observed+'))'
    return '(('+all_proofs+') and on() ('+single_component('preparation_bytes','mac-cpu')+')) * 0 - 12'



def staged_bytes(node: str) -> str:
    query=copy_snapshot(node,'retained_staged_prefix_bytes')
    return query+' or on() ('+initial_pending()+')' if node=='mac-cpu' else query


def planned_bytes(node: str) -> str:
    query=copy_snapshot(node,'target_bytes')
    return query+' or on() ('+count('preparation_initial',node,'planned_target_bytes')+')' if node=='mac-cpu' else query


def byte_snapshot_age(node: str) -> str:
    query=age('preparation_bytes',node)
    return query+' or on() ('+initial_pending()+')' if node=='mac-cpu' else query


def physical_copy_age() -> str:
    control=phase('preparation_control','still-fawn-host/cpu')
    return '(('+age('preparation_control','still-fawn-host/cpu')+') and on() ('+control+')) or on() (('+age('preparation_bytes','still-fawn-host/cpu')+') and on() (('+physical_copy_phase()+') == 29))'


def build() -> dict:
    """One fixed topology, percentage placement, scalar alias per field, no motion."""
    if set(PREPARATION_LANES)!=PREPARATION_BACKENDS:raise ValueError('unmapped_preparation_lane')
    if set(UPLOAD_DESTINATIONS)!=set(NODES[2:]):raise ValueError('unmapped_cache_upload_destination')
    targets, elements, overrides, bindings = [], [], [], {}
    routes = []
    initial_maps=[{'type':'value','options':{'-8':{'text':'First extent','color':'#e0b400'},'-9':{'text':'Metadata wait','color':'#e0b400'},'-10':{'text':'Awaiting child','color':'#e0b400'},'-11':{'text':'Initial work','color':'#e0b400'},'-12':{'text':'N/A','color':'#9ba3ae'}}}]
    absent_age=[{'type':'value','options':{str(k):{'text':'No proof yet','color':'#e0b400'} for k in (-8,-9,-10,-11)}}]
    unknown = {'type': 'value', 'options': {'-1': {'text': 'Missing', 'color': '#e02f44'},'-5':{'text':'Queue locked','color':'#e02f44'}}}

    def place(x: float, y: float, w: float, h: float) -> dict:
        return {'left': 100*x/WIDTH, 'right': 100*(WIDTH-x-w)/WIDTH,
                'top': 100*y/HEIGHT, 'bottom': 100*(HEIGHT-y-h)/HEIGHT}

    def element(name: str, kind: str, x: float, y: float, w: float, h: float, config: dict, background: str = 'transparent', border: str | None = None) -> dict:
        item = {'name': name, 'type': kind, 'constraint': {'horizontal': 'scale', 'vertical': 'scale'},
                'placement': place(x,y,w,h), 'config': config,
                'background': {'color': {'fixed': background}}}
        if border:
            item['border'] = {'color': {'fixed': border}, 'width': 1, 'radius': 8}
        elements.append(item)
        return item

    def text(name: str, value: str, x: float, y: float, w: float, h: float, size: int = 16, color: str = 'text', align: str = 'center') -> dict:
        return element(name, 'text', x,y,w,h,
                       {'text': {'fixed': value, 'mode': 'fixed'}, 'align': align,
                        'valign': 'middle', 'size': size, 'color': {'fixed': color}})

    def value(name: str, query: str, x: float, y: float, w: float, h: float, unit: str = 'locale', decimals: int = 0, mappings: list | None = None, size: int = 21) -> dict:
        ref = f'F{len(targets)+1}'
        # Only this display expression receives the negative sentinel. It never
        # enters a producer, arithmetic, rates or any other target expression.
        display = f'({query}) or on() vector(-1)'
        if name in ('Registered videos','Unfinished sources','Accepted evidence','All useful rate','Unattributed useful rate') or name.endswith(' useful rate'):
            locked=exported(metric('queue_observation_available',',reason="queue_read_locked"')+' == 0')
            display=f'({query}) or on() (max({locked}) * 0 - 5) or on() vector(-1)'
        targets.append({'refId': ref, 'expr': display, 'legendFormat': name,
                        'instant': True, 'range': False, 'format': 'time_series'})
        bindings[name] = {'refId': ref, 'query': query}
        properties = [{'id':'unit','value':unit}, {'id':'decimals','value':decimals},
                      {'id':'mappings','value':(mappings or []) + [unknown]}]
        overrides.append({'matcher':{'id':'byName','options':name},'properties':properties})
        return element(name, 'metric-value',x,y,w,h,
                       {'text':{'field':name,'fixed':'','mode':'field'},'align':'center',
                        'valign':'middle','size':size,'color':{'fixed':'text'}})

    def box(name: str, title: str, x: float, y: float, w: float, h: float, color: str = '#303943') -> dict:
        result = element(name, 'rectangle',x,y,w,h,
                         {'text':{'fixed':'','mode':'fixed'}}, border=color)
        text(name+'-title',title,x+5,y+8,w-10,30,16)
        return result

    def arrow(source: dict, target: dict) -> None:
        def point(item: dict, right: bool) -> tuple[float, float]:
            p = item['placement']
            return ((100-p['right'] if right else p['left'])*WIDTH/100,
                    (p['top']+100-p['bottom'])*HEIGHT/200)
        x1,y1=point(source,True);x2,y2=point(target,False)
        routes.append(f'<line data-source="{source["name"]}" data-target="{target["name"]}" '
                      f'x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" '
                      'stroke="#626d7a" stroke-width="2" marker-end="url(#arrow)"/>')


    text('heading','Household video pipeline',15,0,1020,38,22,align='left')
    text('scope','Live observations · arrows show route, not movement',15,38,1050,28,13,'#9ba3ae',align='left')
    text('report-label','Report age',1210,0,210,25,14,'#9ba3ae')
    value('Reporter age',f'time() - max({metric("exporter_timestamp_seconds")})',1210,27,210,32,'s',0,size=18)

    library = box('library','Library',15,225,155,165)
    value('Registered videos',f'max({queue_value(metric("eligible"))})',20,268,145,38,size=22)
    text('library-unit','registered videos',20,307,145,22,14,'#9ba3ae')
    pending = f'sum(max by(state) ({queue_value(metric("items", ",state=~\"pending|running|blocked_source\""))}))'
    value('Unfinished sources',pending,20,339,145,28,'suffix: left',0,size=17)

    element('prepare-backend-group','rectangle',195,65,280,450,{'text':{'fixed':'','mode':'fixed'}},border='#5794f2')['border']['width']=2
    text('prepare-backend-heading','Prepare & copy',202,70,266,24,16,'#b3d7ff')
    text('prepare-backend-subheading','by backend',202,95,266,22,14,'#b3d7ff')
    text('prepare-original-source','From Pumped-piglet originals',202,119,266,14,9,'#9ba3ae')
    phase_map = [{'type':'value','options':{**{str(code):{'text':label} for code,(label,_) in PHASES.items()},'29':{'text':'Bytes complete'}}}]
    prep = box('preparation',' → '.join(PREPARATION_LANES['mac-cpu']),215,140,230,150)
    elements[-1]['config']['size']=14
    value('Preparation phase','('+phase('preparation','library')+') or on() ('+phase('source_supervisor','library')+')',290,180,150,23,mappings=phase_map,size=11)
    value('Preparation processes',count('preparation','library','active_processes'),292,205,148,22,'locale',size=13)
    text('prep-phase-label','Phase',220,180,65,23,10,align='left')
    text('prep-alive-label','Owned prep',220,205,70,22,9,align='left')
    text('prep-bytes-label','Retained bytes / planned size',220,230,220,14,10,'#9ba3ae')
    value('Mac lane retained bytes',staged_bytes('mac-cpu'),220,245,100,22,'bytes',1,mappings=initial_maps,size=11)
    value('Mac lane planned size',planned_bytes('mac-cpu'),340,245,100,22,'bytes',1,mappings=initial_maps,size=11)
    text('mac-progress-separator','/',322,245,16,22,11,'#9ba3ae')
    text('mac-byte-age-label','Byte age',220,269,75,18,9,align='left')
    value('Mac lane byte age',byte_snapshot_age('mac-cpu'),305,269,135,18,'s',0,mappings=absent_age+initial_maps,size=10)

    shared=box('shared-input-rate','Shared household input',15,90,160,110)
    elements[-1]['config']['size']=12
    source_rate=native(metric('flow_rate_per_second',',component="transport",node="household-ledger",unit="bytes"'),'transport','household-ledger')
    value('Measured source bytes',source_rate,20,130,150,30,'binBps',1,size=18)
    text('shared-rate-basis','Settled ledger bytes/s',20,164,150,18,10,'#9ba3ae')
    value('Shared input observation age',age('transport','household-ledger'),20,182,150,16,'s',0,size=10)

    ready=box('ready-buffer','Ready buffer',505,140,170,165)
    runnable=count('ready','mac-cpu','runnable_chunks')
    ready_value=value('Runnable chunks',runnable,511,180,158,38,mappings=[{'type':'value','options':{'0':{'text':'0 · empty','color':'#9ba3ae'}}}],size=22)
    ready_value['background']={'color':{'field':'Runnable chunks','fixed':'transparent'}}
    overrides[-1]['properties'].append({'id':'thresholds','value':{'mode':'absolute','steps':[{'value':None,'color':'#4a515b'},{'value':0,'color':'#303943'},{'value':1,'color':'#244d76'}]}})
    text('ready-unit','chunks · local compute',510,220,160,18,10,'#9ba3ae')
    text('whole-source-label','Whole sources',510,242,100,18,10,'#9ba3ae')
    value('Ready whole sources',count('ready','library','runnable_sources'),610,242,60,20,'locale',size=13)
    text('ready-note','Held / claimed excluded',510,265,160,15,9,'#9ba3ae')
    source_component='prepared_source_arrivals'
    ready_rate=native(f'{metric("flow_rate_per_second", ",component=\"prepared_source_arrivals\",node=\"mac-cpu\",unit=\"sources\"")} * 60',source_component,'mac-cpu')
    source_state=phase(source_component,'mac-cpu')
    ready_rate+=' or on() ((('+source_state+') == 30) * 0 - 2) or on() ((('+source_state+') == 31) * 0 - 3)'
    value('Ready arrivals',ready_rate,580,308,95,20,'locale',1,mappings=[{'type':'value','options':{'-2':{'text':'Partial window','color':'#e0b400'},'-3':{'text':'Incomplete','color':'#e02f44'}}}],size=11)
    text('ready-rate-label','Prepared/min',505,308,75,20,9,align='left')

    remote_prep=box('remote-preparation',PREPARATION_LANES['still-fawn-host/cpu'][0],215,330,230,150)
    elements[-1]['config']['size']=14
    elements[-1]['placement']=place(220,336,220,22)
    text('still-preparation-destination','→ '+PREPARATION_LANES['still-fawn-host/cpu'][1],220,358,220,14,10,'#9ba3ae')
    text('still-phase-label','State / proof',220,373,75,22,9,align='left')
    value('Still host copy phase',physical_copy_phase(),300,373,140,22,mappings=phase_map,size=10)
    text('still-process-basis','Basis: copy-controller snapshot',220,397,220,16,10,'#9ba3ae')
    text('still-bytes-label','Retained bytes / planned size',220,416,220,14,10,'#9ba3ae')
    value('Still lane retained bytes',staged_bytes('still-fawn-host/cpu'),220,432,100,22,'bytes',1,mappings=initial_maps,size=11)
    value('Still lane planned size',planned_bytes('still-fawn-host/cpu'),340,432,100,22,'bytes',1,mappings=initial_maps,size=11)
    text('still-progress-separator','/',322,432,16,22,11,'#9ba3ae')
    text('still-byte-age-label','Byte age',220,456,75,18,9,align='left')
    value('Still lane byte age',byte_snapshot_age('still-fawn-host/cpu'),305,456,135,18,'s',0,mappings=absent_age+initial_maps,size=10)
    text('still-state-age-label','State/proof age',215,484,100,18,9,align='left')
    value('Still preparation state age',physical_copy_age(),320,484,125,18,'s',0,size=10)
    remote_cache=box('remote-cache','Still-host cache',505,330,170,125)
    elements[-1]['config']['size']=13
    value('Still host staged bytes',copy_snapshot('still-fawn-host/cpu','retained_staged_prefix_bytes'),510,371,160,35,'bytes',1,size=20)
    text('remote-ready-unit','Retained staged bytes',510,412,160,22,11,'#9ba3ae')
    text('remote-ready-note','Staged is not ready',510,438,160,16,10,'#9ba3ae')

    compute_boxes = []
    for i,node in enumerate(NODES):
        y = 67 + i*82
        group = box('compute-'+str(i),NAMES[node],725,y,290,74)
        elements[-1]['config']['size'] = 13
        elements[-1]['config']['align'] = 'left'
        elements[-1]['placement'] = place(732,y+3,190,27)
        value(NAMES[node]+' useful rate',saved_rate(node),925,y+3,82,27,'suffix: /min',2,size=12)
        component='compute' if node=='mac-cpu' else 'remote_service'
        text('compute-alive-'+str(i),'Obs.' if node=='mac-cpu' else 'Svc≥',732,y+36,42,25,10,align='left')
        kind='active_processes' if node=='mac-cpu' else 'observed_services'
        missing=[{'type':'value','options':{'-1':{'text':'Missing','color':'#e02f44'}}}]
        value(NAMES[node]+' processes',count(component,node,kind),774,y+36,53,25,'locale',mappings=missing,size=12)
        state=phase(component,node)
        seen=age(component,node)
        if node!='mac-cpu':
            state='('+state+') or on() ('+phase('remote_control',node)+')'
            seen='('+seen+') or on() ('+age('remote_control',node)+')'
        lane_mapping=[]
        if node=='still-fawn-host/cpu':
            retry='('+phase('preparation_control',node)+') == 19'
            state+=' or on() (('+retry+') * 0 - 7)'
            seen='(('+age('remote_service',node)+') and on() ('+phase('remote_service',node)+')) or on() (('+age('preparation_control',node)+') and on() ('+retry+'))'
            lane_mapping=[{'type':'value','options':{'-7':{'text':'Lane retry','color':'#e0b400'}}}]
        value(NAMES[node]+' phase',state,831,y+36,120,25,mappings=phase_map+missing+lane_mapping,size=10)
        value(NAMES[node]+' seen',seen,954,y+36,55,25,'s',0,mappings=missing,size=11)
        compute_boxes.append(group)
    text('compute-heading','Compute routes · observed processes',710,35,320,25,14)

    publication = box('publication','Publication',1095,225,165,165)
    value('Publication phase',phase('publication','mac-cpu'),1153,276,102,29,mappings=phase_map,size=13)
    value('Publication processes',count('publication','mac-cpu','active_processes'),1153,312,102,27,'locale',size=15)
    value('Publication pending',count('publication_queue','mac-cpu','pending_outputs'),1160,348,95,25,'locale',size=13)
    text('publication-phase-label','Phase',1100,276,53,29,11,align='left')
    text('publication-alive-label','Obs.',1100,312,53,27,11,align='left')
    text('publication-pending-label','Pending',1100,348,60,25,11,align='left')
    text('publication-note','Mac-owned publication lane',1080,402,195,25,13,'#9ba3ae')

    saved = box('saved','Saved',1310,225,120,165)
    value('Accepted evidence',f'max({queue_value(metric("items", ",state=\"complete\""))})',1315,268,110,38,size=22)
    text('saved-unit','new videos',1315,307,110,22,14,'#9ba3ae')
    value('All useful rate',saved_rate(),1315,341,110,29,'suffix: /min',2,size=18)
    arrow(library,prep);arrow(prep,ready);arrow(ready,compute_boxes[0])
    arrow(library,remote_prep);arrow(remote_prep,remote_cache)
    arrow(remote_cache,compute_boxes[1])
    upload=box('cache-upload','Mac-cache uploads',490,465,200,45)
    elements[-1]['config']['size']=11
    elements[-1]['placement']=place(495,468,190,18)
    text('upload-destinations','→ '+' · '.join(UPLOAD_DESTINATIONS[node] for node in NODES[2:]),495,488,190,16,9,'#9ba3ae')
    arrow(prep,upload)
    for group in compute_boxes[2:]:arrow(upload,group)
    arrow(compute_boxes[0],publication)
    remote_adoption=box('remote-adoption','Remote adoption',1095,462,165,74)
    elements[-1]['config']['size']=12
    value('Remote adoption phase',phase('remote_adoption','library'),1100,492,155,20,mappings=phase_map,size=11)
    value('Remote adoption children',count('remote_adoption','library','active_processes'),1100,514,70,18,'suffix: child',0,size=10)
    value('Remote adoption seen',age('remote_adoption','library'),1175,514,80,18,'s',0,size=10)
    for group in compute_boxes[1:]:arrow(group,remote_adoption)
    arrow(remote_adoption,saved)
    arrow(publication,saved)

    text('prep-seen-label','State age',215,296,85,18,9,'#9ba3ae',align='left')
    value('Preparation seen','('+age('preparation','library')+' and on() ('+phase('preparation','library')+')) or on() ('+age('source_supervisor','library')+' and on() ('+phase('source_supervisor','library')+'))',305,296,140,18,'s',0,size=10)
    text('chunk-seen-label','Chunks age',510,283,90,17,9,'#9ba3ae')
    value('Ready seen',age('ready','mac-cpu'),600,282,70,20,'s',0,size=10)
    value('Publication seen',age('publication','mac-cpu'),1095,443,165,26,'s',0,size=14)
    text('seen-label','B/s: shared settled household receipts, not Mac-only or socket speed.',15,520,620,28,12,'#9ba3ae',align='left')
    text('readiness-label','Obs.=Mac processes; Svc≥=remote service lower bound, not model slots. Missing coverage fails acceptance.',15,550,1000,28,11,'#9ba3ae',align='left')
    text('canonical-note','Evidence outputs · highlights and canonical publication separate.',15,581,650,28,12,'#9ba3ae',align='left')
    text('trace-gap','Stage traces: local journal only · Tempo delivery unverified',15,611,1400,24,11,'#9ba3ae',align='left')
    value('Unattributed useful rate',saved_rate('unknown'),1080,548,350,28,'suffix: unattributed videos/min',2,size=14)
    text('window-note','Useful output: original native 15-minute acceptance window',850,581,580,28,12,'#9ba3ae')

    # Canvas 12 native connections retain old pixel endpoints after sidebar
    # resizing. A static SVG in the native percentage-sized background follows
    # the exact same coordinate system as the boxes, including live resizes.
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1440 640" '
           'preserveAspectRatio="none"><defs><marker id="arrow" viewBox="0 0 10 10" '
           'refX="10" refY="5" markerWidth="8" markerHeight="8" orient="auto">'
           '<path d="M0 0L10 5L0 10Z" fill="#626d7a"/></marker></defs>'
           + ''.join(routes) + '</svg>')
    route_background = {'size':'fill','image':{'mode':'fixed','fixed':
        'data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()+'#:/static-routes'}}

    panel = {'id':1,'type':'canvas','title':'Live pipeline · household video evidence',
        'datasource':{'type':'prometheus','uid':'prometheus'},'gridPos':{'x':0,'y':0,'w':24,'h':14},
        'targets':targets,'fieldConfig':{'defaults':{'unit':'short','decimals':0,'noValue':'Telemetry missing',
            'color':{'mode':'thresholds'},'thresholds':{'mode':'absolute','steps':[{'color':'text','value':None}]},
            'mappings':[unknown]},'overrides':overrides},
        'options':{'inlineEditing':False,'panZoom':False,'infinitePan':False,'showAdvancedTypes':False,
                   'root':{'name':'Household flow','type':'frame','elements':elements,'background':route_background}},
        'description':'Three clocks: native<=30s at reporter capture, report delivery<=55s, scrape sample<=40s; max original source age85s. Values are last observed, not alive-now. Native snapshots only. Process counts are not CPU advancement. Runnable chunks and whole-source candidates use different native clocks and units; source candidates exclude held/claimed snapshots and require native dispatch revalidation. Missing source/ready rates or remote activity remain unknown. Arrows show dependencies, never measured packet motion. Saved counts are private evidence, not reviewed highlights or canonical publication.',
        'links':[{'title':'Workload overview','url':'/d/knowledge-index/knowledge-index?viewPanel=panel-302','targetBlank':False}]}
    dashboard = {'uid':UID,'title':'Household video · live pipeline','schemaVersion':39,'version':1,
        'editable':False,'timepicker':{'refresh_intervals':['5s','10s','15s','30s','1m','5m']},'refresh':'15s','timezone':'browser','time':{'from':'now-30m','to':'now'},
        'links':[{'title':'Video overview','url':'/d/knowledge-index/knowledge-index?viewPanel=panel-302'},
                 {'title':'Workload owners','url':'/d/knowledge-index/knowledge-index?viewPanel=panel-9130'}],
        'templating':{'list':[{'name':'instance','label':'Reporter target','type':'query',
            'datasource':{'type':'prometheus','uid':'prometheus'},
            'query':'label_values(knowledge_index_video_exporter_timestamp_seconds, instance)',
            'multi':True,'includeAll':True,'allValue':'.*','current':{'text':'All','value':'$__all'},'refresh':1}]},
        'panels':[panel]}
    # The overview remains intact. This dedicated detail panel distinguishes
    # preparation executors and destination caches instead of repeating a fleet
    # aggregate under each node. Historical byte snapshots keep their own age.
    targets,elements,overrides,bindings=[],[],[],{}
    text('prep-detail-heading','Preparation / copy by executor and destination',20,0,1350,55,20,align='left')
    headers=[('Backend',20,180),('Originals → cache',210,300),('Phase / last copy proof',530,190),('Staged snapshot',740,160),('Planned size',915,140),('Verified',1070,150),('Bytes age',1240,160)]
    for title,x,w in headers:text('column-'+title,title,x,70,w,45,13,'#9ba3ae')
    snapshot_count=copy_snapshot
    for i,node in enumerate(('mac-cpu','still-fawn-host/cpu')):
        y=150+i*155
        text('route-backend-'+node,NAMES[node],20,y,180,65,18,align='left')
        destination='Mac cache' if node=='mac-cpu' else 'Physical still-fawn cache'
        text('route-path-'+node,'Pumped-piglet originals → '+destination,210,y,300,80,14)
        expr=phase('preparation','library') if node=='mac-cpu' else physical_copy_phase()
        value('Route phase '+node,expr,530,y,190,65,mappings=phase_map,size=14)
        staged=staged_bytes(node);planned=planned_bytes(node)
        value('Staged bytes '+node,staged,740,y,160,65,'bytes',1,mappings=initial_maps,size=15)
        value('Target bytes '+node,planned,915,y,140,65,'bytes',1,mappings=initial_maps,size=18)
        verified='('+snapshot_count(node,'verified_prefix_bytes')+') or on() (('+snapshot_count(node,'post_access_pending_sources')+' > 0) * 0 - 2)'
        if node=='mac-cpu':
            verified+=' or on() ('+initial_pending()+') or on() (('+snapshot_count(node,'missing_snapshot_sources')+' > 0) * 0 - 4)'
        value('Verified bytes '+node,verified,1070,y,150,65,'bytes',1,mappings=[{'type':'value','options':{'-2':{'text':'Checking access','color':'#e0b400'},'-4':{'text':'Telemetry missing','color':'#e02f44'}}}]+initial_maps,size=15)
        byte_age=byte_snapshot_age(node);proofs=snapshot_count(node,'observed_sources');scope=snapshot_count(node,'sources')
        if node=='mac-cpu':
            proofs+=' or on() ('+count('preparation_initial',node,'observed_range_sources')+')'
            scope+=' or on() ('+count('preparation_initial',node,'scope_sources')+')'
        absent_age=[{'type':'value','options':{str(k):{'text':'No proof yet','color':'#e0b400'} for k in (-8,-9,-10,-11)}}]
        value('Byte snapshot age '+node,byte_age,1240,y,160,65,'s',0,mappings=absent_age+initial_maps,size=14)
        value('Source observations '+node,proofs,740,y+72,160,40,'suffix: range-proof versions',0,mappings=initial_maps,size=10)
        value('Target sources '+node,scope,915,y+72,140,40,'suffix: planned versions',0,mappings=initial_maps,size=10)
        if node=='mac-cpu':
            text('initial-clock-label','Initial state / own age',530,y+115,190,25,10,'#9ba3ae')
            value('Initial-source state','('+phase('preparation_initial',node)+') or on() ('+no_initial_sources()+')',740,y+115,160,25,mappings=phase_map+initial_maps,size=10)
            value('Initial-source observation age','('+age('preparation_initial',node)+') or on() ('+no_initial_sources()+')',915,y+115,140,25,'s',0,mappings=initial_maps,size=10)
    text('prep-detail-note','Lifecycle is not a byte proof. N/A initial state requires every scoped source to have a retained range proof.',20,480,1380,50,13,'#9ba3ae',align='left')
    text('prep-detail-scope','Planned size uses version/request metadata. Verified prefixes require bound ranges and post-access checks; byte and child clocks stay separate.',20,535,1380,55,12,'#9ba3ae',align='left')
    text('source-rate-scope','Prepared Mac-supply source versions · trailing300s · independent clock',20,600,900,25,11,'#9ba3ae',align='left')
    value('Prepared-source rate observation age',age('prepared_source_arrivals','mac-cpu'),1100,600,300,25,'s',0,size=12)
    dashboard['panels'].append({'id':2,'type':'canvas','title':'Preparation routes · original source → executor / cache',
        'datasource':{'type':'prometheus','uid':'prometheus'},'gridPos':{'x':0,'y':14,'w':24,'h':9},
        'targets':targets,'fieldConfig':{'defaults':{'noValue':'Telemetry missing','mappings':[unknown]},'overrides':overrides},
        'options':{'inlineEditing':False,'panZoom':False,'infinitePan':False,'showAdvancedTypes':False,
                   'root':{'name':'Preparation routes','type':'frame','elements':elements}},
        'description':'Actual registered Mac and physical still-fawn preparation routes. Compute-only nodes are not invented preparation executors. Snapshot bytes are never whole-library coverage or ready counts. Missing required telemetry keeps operational acceptance open. Initial lifecycle age is the oldest bound child observation or original dispatch in that cohort; it never timestamps byte evidence. N/A initial lifecycle requires a single reporting identity with positive matching scope/range-proof counts.'})
    return dashboard
