"""Test semantic choice with the full schema; no household data or media access."""
import json
from pathlib import Path
from classifier import MODEL,MODEL_DIGEST,SCHEMA
from probe_model import remote,INSTALL,RUNNER

PREFIX='import json,urllib.request,time\n'
PROGRAM=r'''
base='http://ollama-lb.ollama.svc.cluster.local'
def call(route,body=None):
 req=urllib.request.Request(base+route,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=120) as r:return json.load(r)
actual=next(m for m in call('/api/tags')['models'] if m['name']==model)
if actual['digest']!=pin:raise ValueError('model_changed')
results=[]
for name,prompt,expected in [('missing','There are no observations and no context. Return unknown, null bounds, and no evidence.', ['unknown']),('street','The only supplied context describes people walking past Chinese street shops. No pose sequence or actor timing is supplied. This is not cricket. Return other or unknown, null bounds, and no evidence.', ['other','unknown'])]:
 response=call('/api/chat',{'model':model,'stream':False,'think':False,'format':schema,'messages':[{'role':'system','content':'Classify supplied evidence; do not assume a sport. JSON only.'},{'role':'user','content':prompt}], 'options':{'temperature':0,'num_ctx':4096,'num_predict':256,'num_batch':32,'num_thread':2}})
 doc=json.loads(response['message']['content']);results.append({'name':name,'expected':expected,'response':response,'passes_non_bowling_control':doc['action'] in expected and doc['start_index'] is None and doc['end_index'] is None and not doc['evidence_indices']})
print(json.dumps({'purpose':'synthetic_semantic_control_not_household_accuracy','results':results,'running':call('/api/ps'),'model_digest':pin}))
'''
if __name__=='__main__':
 program=PREFIX+'model='+repr(MODEL)+';pin='+repr(MODEL_DIGEST)+';schema=json.loads('+repr(json.dumps(SCHEMA))+')\n'+PROGRAM
 result=remote('pumped-piglet',INSTALL,{'runner':RUNNER,'probe':program})
 Path('/private/tmp/action-slice-controls-start.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
