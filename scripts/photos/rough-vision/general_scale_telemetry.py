"""Actual SDK spans with physical host and engine kept separate."""
from pathlib import Path
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from rollout_telemetry import Journal, Telemetry


class GeneralScaleTelemetry(Telemetry):
    def __init__(self, root: Path, profile: str, host: str, engine: str):
        self.root,self.backend=root,host
        self.provider=TracerProvider(resource=Resource.create({
            'service.name':'video-general-enrichment','workload.name':'general-video-rough',
            'workload.run.id':profile,'workload.backend':host,'host.name':host,'execution.engine':engine}))
        self.journal=Journal(root/'spans.sqlite3')
        self.provider.add_span_processor(SimpleSpanProcessor(self.journal))
        self.tracer=self.provider.get_tracer('video.general.scale','1')
