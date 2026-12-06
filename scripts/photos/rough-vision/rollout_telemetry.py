"""Real SDK spans with durable OTLP journal and collector delivery receipts.

Each worker owns only its journal. Piglet owns queue state. Export acknowledgement
is distinguished from Tempo readback; missing provider-internal timing stays null.
"""
import json
import os
from pathlib import Path
import socket
import sqlite3
import threading
import time
from contextlib import closing, contextmanager
from opentelemetry import trace, propagate
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from google.protobuf.json_format import MessageToDict
import base64

def fix_ids(value):
    if isinstance(value,dict):
        for key,item in value.items():
            if key in ('traceId','spanId','parentSpanId'):value[key]=base64.b64decode(item).hex()
            else:fix_ids(item)
    elif isinstance(value,list):
        for item in value:fix_ids(item)

class Journal(SpanExporter):
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.lock=threading.Lock()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('CREATE TABLE IF NOT EXISTS spans(id TEXT PRIMARY KEY, trace_id TEXT, name TEXT, start_ns INTEGER,end_ns INTEGER,packet TEXT,protobuf BLOB,delivered INTEGER DEFAULT 0)')
            db.execute('CREATE INDEX IF NOT EXISTS spans_pending ON spans(delivered,start_ns)')
    def export(self,spans):
        with self.lock, closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.execute('PRAGMA synchronous=FULL')
            for span in spans:
                packet=encode_spans([span]);doc=MessageToDict(packet);fix_ids(doc)
                db.execute('INSERT OR IGNORE INTO spans VALUES(?,?,?,?,?,?,?,0)',
                    (format(span.context.span_id,'016x'),format(span.context.trace_id,'032x'),span.name,span.start_time,span.end_time,json.dumps(doc),packet.SerializeToString()))
        return SpanExportResult.SUCCESS
    def shutdown(self):pass

class Telemetry:
    def __init__(self,root,worker,backend,*,service='household-video-rough',
                 workload='cricket-rough-633',run='scope-59011ab3'):
        self.root=Path(root);self.backend=backend
        self.provider=TracerProvider(resource=Resource.create({'service.name':service,'host.name':socket.gethostname(),
            'workload.name':workload,'workload.run.id':run,'workload.worker':worker,'workload.backend':backend}))
        self.journal=Journal(self.root/'spans.sqlite3')
        self.provider.add_span_processor(SimpleSpanProcessor(self.journal))
        self.tracer=self.provider.get_tracer('household-video.rough-enrichment','2')
    @contextmanager
    def span(self,name,carrier=None,**attributes):
        fields={'workload.stage.id':name.split('.')[0],'workload.backend':self.backend,**{k:v for k,v in attributes.items() if v is not None}}
        context=propagate.extract(carrier) if carrier else None
        with self.tracer.start_as_current_span(name,context=context,attributes=fields,record_exception=False,set_status_on_exception=False) as span:
            try:yield span
            except BaseException as exc:
                span.set_status(trace.Status(trace.StatusCode.ERROR,type(exc).__name__))
                span.set_attribute('error.type',type(exc).__name__)
                raise
    def carrier(self):
        carrier={};propagate.inject(carrier);return carrier
    def flush(self):
        """Retry only stored telemetry, never recompute work to recreate spans."""
        import urllib.request
        endpoint=os.environ.get('OTEL_EXPORTER_OTLP_ENDPOINT','https://photo-otel.app.home.panderosystems.com').rstrip('/')+'/v1/traces'
        delivered=0;errors=[]
        with closing(sqlite3.connect(self.journal.path, timeout=30)) as db, db:
            rows=db.execute('SELECT id,protobuf FROM spans WHERE delivered=0 ORDER BY start_ns LIMIT 1000').fetchall()
            # Batch serialized real SDK spans in one request using the same proto.
            from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
            batch=ExportTraceServiceRequest()
            for _,raw in rows:
                packet=ExportTraceServiceRequest();packet.ParseFromString(raw);batch.resource_spans.extend(packet.resource_spans)
            if rows:
                try:
                    request=urllib.request.Request(endpoint,data=batch.SerializeToString(),headers={'Content-Type':'application/x-protobuf'})
                    with urllib.request.urlopen(request,timeout=10) as response:
                        raw=response.read()
                        from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceResponse
                        answer=ExportTraceServiceResponse();answer.ParseFromString(raw)
                        if answer.partial_success.rejected_spans:raise ValueError('partial_trace_rejection')
                    db.executemany('UPDATE spans SET delivered=1 WHERE id=?',[(r[0],) for r in rows]);delivered=len(rows)
                except Exception as exc:errors.append(type(exc).__name__)
            pending=db.execute('SELECT count(*) FROM spans WHERE delivered=0').fetchone()[0]
        return {'observed':time.time(),'collector_acknowledged':delivered,'pending':pending,'errors':errors,'tempo_readback_verified':False}

def drain(root,budget_seconds=20):
    """Autonomously retry durable telemetry after workers finish or restart."""
    from types import SimpleNamespace
    Path(root).mkdir(parents=True,exist_ok=True)
    started=time.monotonic();out={'observed':time.time(),'pending':0,'delivered':0,'errors':[],'journals':0,'scan_complete':True}
    paths=list(Path(root).rglob('spans.sqlite3'))
    for i,path in enumerate(paths):
        out['journals']+=1
        try:
            with closing(sqlite3.connect(path, timeout=5)) as db:
                pending=db.execute('SELECT count(*) FROM spans WHERE delivered=0').fetchone()[0]
            while pending and time.monotonic()-started<budget_seconds:
                result=Telemetry.flush(SimpleNamespace(journal=SimpleNamespace(path=path)))
                pending=result['pending'];out['delivered']+=result['collector_acknowledged']
                if result['errors']:out['errors']+=result['errors'];break
            out['pending']+=pending
        except Exception as exc:out['errors'].append(type(exc).__name__)
        if time.monotonic()-started>=budget_seconds:
            out['scan_complete']=i==len(paths)-1;break
    out['seconds']=time.monotonic()-started
    target=Path(root)/'telemetry-delivery.json';temporary=target.with_suffix('.partial')
    temporary.write_text(json.dumps(out,sort_keys=True));temporary.replace(target)
    return out
