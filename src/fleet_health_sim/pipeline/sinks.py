# =============================================================================
# Fleet Health Simulator - Sink Abstraction
# =============================================================================
# This module defines the Sink protocol and concrete implementations.
#
# SINK INTERFACE:
# All sinks must implement:
#   write(events) - Write a batch of events
#   flush() - Force pending writes
#   close() - Release resources
#
# IMPLEMENTATIONS:
#   JSONLSink - Writes to local JSONL files with rotation
#   KafkaSink - Placeholder for Kafka output (not implemented)
#
# WHY a Protocol instead of ABC?
# - Protocols are duck-typed (structural subtyping)
# - No inheritance required (less coupling)
# - Works with typing.Protocol for static type checking
# =============================================================================

from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

from fleet_health_sim.config import OutputConfig
from fleet_health_sim.schemas.telemetry import EnrichedTelemetryEvent
from fleet_health_sim.pipeline.writer import RotatingJSONLWriter

logger = logging.getLogger(__name__)


@runtime_checkable
class Sink(Protocol):
    """
    Protocol for telemetry sinks.

    Any class that implements write(), flush(), and close() methods
    with the correct signatures is considered a Sink.

    WHY Protocol?
    - Duck typing: doesn't require inheritance
    - Static type checking: mypy verifies implementations
    - Flexibility: easy to add new sink types
    """

    def write(self, events: list[EnrichedTelemetryEvent]) -> int:
        """
        Write a batch of events to the sink.

        Args:
            events: List of enriched telemetry events

        Returns:
            Number of bytes written (for throughput tracking)
        """
        ...

    def flush(self) -> None:
        """Force any buffered writes to complete."""
        ...

    def close(self) -> None:
        """Release resources and close the sink."""
        ...


class JSONLSink:
    """
    Sink that writes telemetry to JSONL files with rotation.

    JSONL (JSON Lines) format:
    - One JSON object per line
    - Easy to parse line-by-line
    - Works with jq, grep, etc.
    - Human-readable for debugging

    Rotation:
    - Files rotate when they reach size threshold
    - Old files are named with timestamp suffix
    - Optional gzip compression for rotated files

    Example:
        sink = JSONLSink(config.output)
        sink.write(events)  # Writes to ./output/telemetry.jsonl
        sink.close()        # Closes file, final rotation if needed
    """

    def __init__(self, config: OutputConfig) -> None:
        """
        Initialize JSONL sink.

        Args:
            config: Output configuration with JSONL settings
        """
        self.config = config
        jsonl_config = config.jsonl

        self._writer = RotatingJSONLWriter(
            base_path=jsonl_config.path,
            max_size_mb=jsonl_config.rotate_size_mb,
            rotate_interval_sec=jsonl_config.rotate_interval_sec,
            compress=jsonl_config.compress,
        )

        logger.info(
            f"JSONL sink initialized: path={jsonl_config.path}, "
            f"rotate_size={jsonl_config.rotate_size_mb}MB"
        )

    def write(self, events: list[EnrichedTelemetryEvent]) -> int:
        """
        Write events to JSONL file.

        Args:
            events: List of enriched telemetry events

        Returns:
            Number of bytes written
        """
        if not events:
            return 0

        bytes_written = 0
        for event in events:
            line = event.to_jsonl_line() + "\n"
            bytes_written += self._writer.write(line)

        return bytes_written

    def flush(self) -> None:
        """Flush buffered writes to disk."""
        self._writer.flush()

    def close(self) -> None:
        """Close the sink and finalize output."""
        self._writer.close()
        logger.info("JSONL sink closed")


class KafkaSink:
    """
    Placeholder sink for Kafka/Redpanda output.

    This is a placeholder implementation that logs a warning.
    The full implementation would use confluent-kafka to produce messages.

    To enable Kafka:
    1. Install: pip install confluent-kafka
    2. Set output.sink_type = "kafka" in config
    3. Configure bootstrap_servers and topic

    Example config:
        output:
          sink_type: kafka
          kafka:
            bootstrap_servers: localhost:9092
            topic: gpu-telemetry
    """

    def __init__(self, config: OutputConfig) -> None:
        """
        Initialize Kafka sink (placeholder).

        Args:
            config: Output configuration with Kafka settings
        """
        self.config = config
        kafka_config = config.kafka

        # Check if confluent-kafka is available
        try:
            import confluent_kafka  # noqa: F401
            self._producer = None  # Would create Producer here
            self._available = True
            logger.warning(
                "Kafka sink: confluent-kafka is installed but full implementation "
                "is not yet available. Events will be dropped."
            )
        except ImportError:
            self._available = False
            logger.warning(
                "Kafka sink requested but confluent-kafka is not installed. "
                "Install with: pip install confluent-kafka. "
                "Events will be dropped."
            )

        logger.info(
            f"Kafka sink initialized (placeholder): "
            f"servers={kafka_config.bootstrap_servers}, "
            f"topic={kafka_config.topic}"
        )

    def write(self, events: list[EnrichedTelemetryEvent]) -> int:
        """
        Write events to Kafka (placeholder - currently drops events).

        In a real implementation, this would:
        1. Serialize events to JSON
        2. Produce to Kafka topic with key = gpu_id
        3. Track delivery callbacks for reliability

        Args:
            events: List of enriched telemetry events

        Returns:
            Number of bytes "written" (for tracking)
        """
        if not events:
            return 0

        if not self._available:
            # Drop events but return estimated size for throughput tracking
            return sum(len(e.to_jsonl_line()) for e in events)

        # Placeholder: would produce to Kafka here
        bytes_written = 0
        for event in events:
            # In real implementation:
            # key = event.gpu_id.encode('utf-8')
            # value = event.model_dump_json().encode('utf-8')
            # self._producer.produce(topic, key=key, value=value)
            bytes_written += len(event.to_jsonl_line())

        return bytes_written

    def flush(self) -> None:
        """Flush Kafka producer (placeholder)."""
        if self._available and self._producer is not None:
            pass  # self._producer.flush()

    def close(self) -> None:
        """Close Kafka producer (placeholder)."""
        if self._available and self._producer is not None:
            pass  # self._producer.flush(); cleanup
        logger.info("Kafka sink closed (placeholder)")


def create_sink(config: OutputConfig) -> Sink:
    """
    Factory function to create the appropriate sink based on config.

    Args:
        config: Output configuration

    Returns:
        Configured Sink instance

    Raises:
        ValueError: If sink type is unknown
    """
    sink_type = config.sink_type

    if sink_type == "jsonl":
        return JSONLSink(config)
    elif sink_type == "kafka":
        return KafkaSink(config)
    else:
        raise ValueError(f"Unknown sink type: {sink_type}. Valid types: jsonl, kafka")
