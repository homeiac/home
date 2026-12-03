"""Read collector endpoints and test transport from the actual Daft driver."""
import json
import os
from pathlib import Path
import subprocess
from check_api import kubectl_command

READ='''import json,socket,urllib.request
out={}
for name,port in [('photo-otel.monitoring.svc.cluster.local',4318)]:
 try:
  out['resolved']=socket.gethostbyname(name)
  with socket.create_connection((name,port),timeout=3):out['tcp']='connected'
  req=urllib.request.Request('http://'+name+':'+str(port)+'/v1/metrics',data=b'',headers={'Content-Type':'application/x-protobuf'})
  with urllib.request.urlopen(req,timeout=3) as response:out['empty_otlp_status']=response.status
 except Exception as error:out['error']=type(error).__name__+': '+str(error)
print(json.dumps(out))'''

if __name__=='__main__':
 env={**os.environ,'KUBECONFIG':str(Path.home()/'kubeconfig')}
 command=kubectl_command()+['--request-timeout=10s']
 def read(args):
  p=subprocess.run(command+args,env=env,text=True,capture_output=True,timeout=15)
  return {'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
 result={
  'deployment':read(['-n','monitoring','get','deployment','photo-otel','-o','json']),
  'endpoints':read(['-n','monitoring','get','endpointslice','-l','kubernetes.io/service-name=photo-otel','-o','json']),
  'pods':read(['-n','monitoring','get','pods','-l','app=photo-otel','-o','json']),
  }
 pods=read(['-n','claudecodeui','get','pods','-l','app.kubernetes.io/instance=household-video-daft,app.kubernetes.io/component=video-driver','-o','json'])
 if pods['exit']==0:
  live=[p for p in json.loads(pods['stdout'])['items'] if not p['metadata'].get('deletionTimestamp') and
    any(c.get('state',{}).get('running') for c in p['status'].get('containerStatuses',[]))]
  if live:
   name=max(live,key=lambda p:p['metadata']['creationTimestamp'])['metadata']['name']
   result['driver_transport']=read(['-n','claudecodeui','exec',name,'--','python','-c',READ])
 metrics=read(['get','--raw','/api/v1/namespaces/monitoring/services/http:photo-otel:8889/proxy/metrics'])
 result['daft_metrics']={'exit':metrics['exit'],'lines':[s for s in metrics['stdout'].splitlines() if s.startswith(('daft_','household_video_daft_'))],
  'stderr':metrics['stderr']}
 (Path(__file__).parent/'private/otel-delivery.json').write_text(json.dumps(result,indent=2))
 print(json.dumps(result))
