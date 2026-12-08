"""Install the existing pinned OpenTelemetry SDK in an isolated Piglet overlay."""
import json

from query_video_example import remote

INSTALL = r'''
import importlib.util,json,os,pathlib,subprocess,sys
python='/var/lib/household-video-daft/venv/bin/python'
root=pathlib.Path('/var/lib/household-video/coordinator-v1/mmaction2-library/face-otel-1.45.2')
root.mkdir(exist_ok=True)
if not (root/'ready').exists():
 subprocess.run([python,'-m','pip','install','--disable-pip-version-check','--only-binary=:all:',
     '--target',str(root),'opentelemetry-sdk==1.45.2','opentelemetry-exporter-otlp-proto-http==1.45.2'],
     stdout=sys.stderr,check=True)
subprocess.run([python,'-c','from opentelemetry.sdk.trace import TracerProvider; from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter'],
               env={**os.environ,'PYTHONPATH':str(root)},check=True)
(root/'ready').touch()
print(json.dumps({'otel_ready':True}))
'''

if __name__ == '__main__':
    print(json.dumps(remote('pumped-piglet',INSTALL,{})))
