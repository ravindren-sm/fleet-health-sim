# =============================================================================
# Fleet Health Simulator - Pipeline Package
# =============================================================================
# This package contains the output pipeline (sinks) for telemetry data.
#
# The Pipeline layer is the final destination for enriched telemetry:
# - Receives EnrichedTelemetryEvents from Agent
# - Writes to configured sink (JSONL files, Kafka, etc.)
# - Handles rotation, batching, and backpressure
#
# SINK ABSTRACTION:
# All sinks implement a common interface:
#   - write(events): Write a batch of events
#   - flush(): Force pending writes to complete
#   - close(): Clean up resources
#
# This makes it easy to swap between local development (JSONL) and
# production (Kafka) without changing upstream code.
# =============================================================================

from fleet_health_sim.pipeline.sinks import Sink, JSONLSink, KafkaSink
from fleet_health_sim.pipeline.writer import RotatingJSONLWriter

__all__ = [
    "Sink",
    "JSONLSink",
    "KafkaSink",
    "RotatingJSONLWriter",
]
