"""Reuse the existing SDK/journal exporter with the finite DB-repair workload ID."""
from pathlib import Path
import time
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from rollout_telemetry import Journal, Telemetry


class EnrichmentTelemetry(Telemetry):
    def __init__(self):
        self.root = Path('/var/lib/household-video/coordinator-v1/enrichment-keys/telemetry') / str(time.time_ns())
        self.backend = 'postgresql/saved-results'
        self.provider = TracerProvider(resource=Resource.create({
            'service.name': 'video-enrichment-publisher', 'workload.name': 'general-video-stage-thin-slice',
            'workload.run.id': 'video-chunk-keys-v1', 'workload.backend': self.backend}))
        self.journal = Journal(self.root / 'spans.sqlite3')
        self.provider.add_span_processor(SimpleSpanProcessor(self.journal))
        self.tracer = self.provider.get_tracer('video.enrichment.publisher', '1')
