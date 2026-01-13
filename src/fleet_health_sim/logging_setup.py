# =============================================================================
# Fleet Health Simulator - Logging Setup
# =============================================================================
# This module configures structured logging with support for both human-readable
# text format and machine-parseable JSON format.
#
# DESIGN PHILOSOPHY:
# - Generous "explainer logs": What is happening and why
# - Clear "execution logs": What ran and how long it took
# - Actionable "error logs": Messages that help you fix problems
#
# WHY not use structlog?
# structlog is great, but adds a dependency. Python's built-in logging with
# custom formatters achieves the same goals with zero extra dependencies.
# If you need more features, swap in structlog later.
# =============================================================================

from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Optional


class JSONFormatter(logging.Formatter):
    """
    Format log records as JSON for machine parsing.

    Output format:
    {"timestamp": "...", "level": "INFO", "logger": "...", "message": "...", ...}

    WHY JSON logging?
    - Easy to parse with jq, Splunk, Elasticsearch, etc.
    - Structured fields can be queried directly
    - Standard format across different services
    """

    def format(self, record: logging.LogRecord) -> str:
        """Format a log record as a JSON line."""
        log_data = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add any extra fields that were passed to the logger
        # e.g., logger.info("msg", extra={"gpu_id": "gpu-001"})
        if hasattr(record, "__dict__"):
            for key, value in record.__dict__.items():
                if key not in (
                    "name", "msg", "args", "levelname", "levelno", "pathname",
                    "filename", "module", "exc_info", "exc_text", "stack_info",
                    "lineno", "funcName", "created", "msecs", "relativeCreated",
                    "thread", "threadName", "processName", "process", "message",
                    "taskName",
                ):
                    # Only add serializable values
                    try:
                        json.dumps(value)
                        log_data[key] = value
                    except (TypeError, ValueError):
                        log_data[key] = str(value)

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data)


class TextFormatter(logging.Formatter):
    """
    Format log records as human-readable text.

    Output format:
    2024-01-15 10:30:00 | INFO     | fleet_health_sim.engine | Message here

    WHY this format?
    - Timestamp: Know when things happened
    - Level: Quick visual scan for errors
    - Logger name: Know which component
    - Message: The actual information
    """

    def __init__(self) -> None:
        """Initialize with our custom format."""
        # Format: timestamp | level (padded) | logger name | message
        super().__init__(
            fmt="%(asctime)s | %(levelname)-8s | %(name)-30s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

    def format(self, record: logging.LogRecord) -> str:
        """Format a log record with colored level for terminal output."""
        # Truncate long logger names to fit in 30 chars
        if len(record.name) > 30:
            record.name = "..." + record.name[-27:]
        return super().format(record)


def setup_logging(
    level: str = "INFO",
    format: str = "text",
    log_file: Optional[str] = None,
) -> None:
    """
    Configure logging for the Fleet Health Simulator.

    This should be called once at application startup, before any other
    logging calls.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)
        format: Output format ("text" for human-readable, "json" for structured)
        log_file: Optional file path to write logs to (in addition to console)

    Example:
        setup_logging(level="DEBUG", format="json")
        logger = logging.getLogger(__name__)
        logger.info("Starting simulation", extra={"gpus": 1000})
    """
    # Convert string level to logging constant
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    # Create formatter based on format choice
    if format.lower() == "json":
        formatter = JSONFormatter()
    else:
        formatter = TextFormatter()

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Remove any existing handlers (important for re-configuration)
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Console handler (always present)
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # File handler (optional)
    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)

    # Log that logging is configured (meta!)
    logger = logging.getLogger(__name__)
    logger.debug(
        f"Logging configured: level={level}, format={format}, "
        f"file={log_file or 'None'}"
    )


class ThroughputLogger:
    """
    Specialized logger for periodic throughput statistics.

    This class accumulates metrics over an interval and logs summary stats.
    It's designed to provide visibility into simulation performance without
    spamming the logs with per-event messages.

    Example usage:
        throughput = ThroughputLogger(interval_ticks=10)
        for tick in simulation:
            events = generate_events()
            throughput.record(tick, len(events), bytes_written)
            throughput.maybe_log(tick)  # Logs every 10 ticks
    """

    def __init__(self, interval_ticks: int = 10) -> None:
        """
        Initialize the throughput logger.

        Args:
            interval_ticks: How often to log (0 = disabled)
        """
        self.logger = logging.getLogger(__name__ + ".throughput")
        self.interval_ticks = interval_ticks
        self.enabled = interval_ticks > 0

        # Accumulator state (reset each interval)
        self._event_count = 0
        self._bytes_written = 0
        self._dropped_count = 0
        self._last_log_tick = 0
        self._interval_start_time: Optional[float] = None

    def record(
        self,
        tick: int,
        event_count: int,
        bytes_written: int,
        dropped: int = 0,
    ) -> None:
        """
        Record metrics for a single tick.

        Args:
            tick: Current tick number
            event_count: Number of events generated
            bytes_written: Bytes written to sink
            dropped: Events dropped (if any)
        """
        if not self.enabled:
            return

        import time
        if self._interval_start_time is None:
            self._interval_start_time = time.time()

        self._event_count += event_count
        self._bytes_written += bytes_written
        self._dropped_count += dropped

    def maybe_log(self, tick: int) -> None:
        """
        Log throughput stats if interval has elapsed.

        Args:
            tick: Current tick number
        """
        if not self.enabled:
            return

        if tick - self._last_log_tick >= self.interval_ticks:
            self._log_stats(tick)
            self._reset()
            self._last_log_tick = tick

    def _log_stats(self, tick: int) -> None:
        """Log accumulated statistics."""
        import time
        elapsed = time.time() - (self._interval_start_time or time.time())

        if elapsed > 0:
            events_per_sec = self._event_count / elapsed
            bytes_per_sec = self._bytes_written / elapsed
            mb_per_sec = bytes_per_sec / (1024 * 1024)
        else:
            events_per_sec = 0
            mb_per_sec = 0

        self.logger.info(
            f"Throughput (tick {tick}): "
            f"{events_per_sec:,.0f} events/sec, "
            f"{mb_per_sec:.2f} MB/sec, "
            f"{self._dropped_count} dropped"
        )

    def _reset(self) -> None:
        """Reset accumulators for next interval."""
        import time
        self._event_count = 0
        self._bytes_written = 0
        self._dropped_count = 0
        self._interval_start_time = time.time()


def get_debug_sampler(sample_rate: float, total_gpus: int, racks: int) -> set[int]:
    """
    Get a set of GPU indices to sample for debug logging.

    This function selects a subset of GPUs to log in debug mode, ensuring
    representation from each rack without overwhelming the logs.

    Args:
        sample_rate: Fraction of GPUs to sample (0.0 - 1.0)
        total_gpus: Total number of GPUs in fleet
        racks: Number of racks in fleet

    Returns:
        Set of GPU indices to include in debug logging

    WHY sampling?
    At 50k GPUs, logging every event would be ~50k lines per tick.
    Sampling 1% gives ~500 lines, which is manageable for debugging.
    We ensure at least 1 GPU per rack for representative coverage.
    """
    import random

    sampled_count = max(1, int(total_gpus * sample_rate))
    gpus_per_rack = total_gpus // racks

    # Ensure at least one GPU per rack
    sampled = set()
    for rack in range(racks):
        rack_start = rack * gpus_per_rack
        sampled.add(rack_start)  # First GPU of each rack

    # Add more random GPUs up to sample_rate
    all_indices = list(range(total_gpus))
    random.shuffle(all_indices)
    for idx in all_indices:
        if len(sampled) >= sampled_count:
            break
        sampled.add(idx)

    return sampled
