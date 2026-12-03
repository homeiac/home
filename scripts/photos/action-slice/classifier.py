"""Learned structured-output classification through the existing local service."""
import json
import subprocess

from prepare import digest,package

MODEL='qwen3:4b'
MODEL_DIGEST='359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7'
PROMPT='''Classify the motion of ONE target body track from already indexed evidence.
You receive normalized 2D joints over time and/or a machine-generated whole-video
summary. Coordinates: x right, y down, hip centered, torso length units. Visibility
0 means missing evidence, not a joint at zero. A whole-video summary can describe
another actor or another time; it does not prove this track's role or timing.
Return cricket_bowling, cricket_batting_stroke, other, or unknown. Use learned
knowledge of movement and supplied context; no observation is a confirmed identity.
Bowling requires a delivery sequence, not merely an arm being raised. A batting
stroke does not establish ball contact, runs or outcomes. Abstain if unsupported.
start_index/end_index refer to supplied real observations and may be null if not
localized. evidence_indices cite only the supplied observation indices. For
context-only input, return null bounds and no pose evidence indices. Never invent
pitch position, objects, identity, hidden joints or sub-frame timing.
Return JSON only, with a concise reason and no unsupported certainty.'''

SCHEMA={'type':'object','properties':{
    'action':{'type':'string','enum':['cricket_bowling','cricket_batting_stroke','other','unknown']},
    'start_index':{'type':['integer','null']},'end_index':{'type':['integer','null']},
    'evidence_indices':{'type':'array','items':{'type':'integer'}},
    'reason':{'type':'string'}},'required':['action','start_index','end_index','evidence_indices','reason'],'additionalProperties':False}

REMOTE=r'''import json,sys,time,urllib.request
p=json.load(sys.stdin);base='http://ollama-lb.ollama.svc.cluster.local'
def call(route,body=None):
 req=urllib.request.Request(base+route,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=180) as r:return json.load(r)
tag=next(v for v in call('/api/tags')['models'] if v['name']==p['model'])
if tag['digest']!=p['model_digest']:raise ValueError('classifier_model_changed')
started=time.time();response=call('/api/chat',p['request']);running=call('/api/ps')
print(json.dumps({'started':started,'finished':time.time(),'model_digest':tag['digest'],'response':response,'running':running}))'''


def request(case,mode,dataset_sha,attempt='initial'):
    features=package(case,mode)
    if len(json.dumps(features))>14000:raise ValueError('input_package_exceeds_frozen_context_budget')
    body={'model':MODEL,'stream':False,'think':False,'format':SCHEMA,
          'messages':[{'role':'system','content':PROMPT},{'role':'user','content':json.dumps(features,separators=(',',':'))}],
          'options':{'temperature':0,'num_ctx':4096,'num_predict':256,'num_batch':32,'num_thread':2},'keep_alive':'5m'}
    value={'case_id':case['case_id'],'attempt':attempt,'dataset_sha256':dataset_sha,'mode':mode,'model':MODEL,
           'model_digest':MODEL_DIGEST,'prepared_sha256':case['prepared']['sha256'],'request':body}
    value['sha256']=digest(value)
    return value


def infer(packet):
    command=['/var/lib/household-video/kubectl','--kubeconfig','/var/lib/household-video/kubeconfig',
             '--request-timeout=15s','-n','claudecodeui','exec','-i','deployment/household-video-daft-video-driver',
             '-c','driver','--','python','-c',REMOTE]
    result=subprocess.run(command,input=json.dumps(packet),capture_output=True,text=True)
    if result.returncode:raise RuntimeError('classifier_transport:'+result.stderr[-1200:])
    return json.loads(result.stdout)


def validate(case,mode,value):
    doc=json.loads(value['response']['message']['content'])
    if not isinstance(doc,dict) or set(doc)!=set(SCHEMA['required']) or doc['action'] not in SCHEMA['properties']['action']['enum'] or not isinstance(doc['reason'],str):
        raise ValueError('classifier_response_contract')
    observations=case['prepared']['observations'];n=len(observations)
    indices=doc['evidence_indices']
    if not isinstance(indices,list) or any(type(i) is not int or not 0<=i<n for i in indices):raise ValueError('unsupported_evidence_index')
    a,b=doc['start_index'],doc['end_index']
    if (a is None)!=(b is None):raise ValueError('partial_time_bounds')
    if a is not None and (type(a) is not int or type(b) is not int or not 0<=a<=b<n):raise ValueError('unsupported_time_bounds')
    if mode=='context_only' and (a is not None or indices):raise ValueError('context_cannot_establish_track_timing')
    if value['model_digest']!=MODEL_DIGEST or value['response'].get('model')!=MODEL:raise ValueError('model_provenance')
    gpu=next((m for m in value['running']['models'] if m['digest']==MODEL_DIGEST),None)
    result={'action':doc['action'],'status':'experimental_candidate','reason':doc['reason'],
            'asset':case['asset'],'source_sha256':case['source_sha256'],'track':case['track'],
            'person_id':None,'identity_status':case['prepared']['identity']['status'],
            'start':None if a is None else {k:observations[a][k] for k in ('time','pts','time_base','origin_pts','sample','occurrence')},
            'end':None if b is None else {k:observations[b][k] for k in ('time','pts','time_base','origin_pts','sample','occurrence')},
            'evidence_occurrences':[observations[i]['occurrence'] for i in indices],
            'gpu_resident_bytes':None if gpu is None else gpu.get('size_vram'),
            'input_tokens':value['response'].get('prompt_eval_count'),
            'output_tokens':value['response'].get('eval_count'),
            'possible_context_truncation':value['response'].get('prompt_eval_count',0)>3500,
            'contact':'unverified','native_accepted':False,'model_digest':MODEL_DIGEST}
    return result
