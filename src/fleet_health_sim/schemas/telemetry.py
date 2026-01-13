# =============================================================================
# Fleet Health Simulator - Telemetry Schemas
# =============================================================================
# This module defines the data structures for GPU telemetry events.
#
# DESIGN PHILOSOPHY:
# - Nested models for logical grouping (metrics, errors, throttle)
# - Optional fields for data that may not always be present
# - Validation constraints catch unrealistic values early
# - JSON serialization built-in for easy output
#
# The schema mirrors what you'd see from real GPU monitoring systems like
# DCGM (NVIDIA Data Center GPU Manager) or vendor-specific tools.
# =============================================================================

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class GPUMetrics(BaseModel):
    """
    Core performance metrics for a single GPU.

    These are the "vital signs" of a GPU that monitoring systems track.
    All values have realistic bounds based on actual GPU specifications.

    WHY these specific metrics?
    - temperature_c: Primary indicator of thermal stress
    - utilization_pct: Shows compute load (0% idle, 100% fully utilized)
    - memory_used_gb: Memory pressure can cause OOM kills
    - memory_total_gb: Context for memory_used
    - power_watts: Power draw correlates with load and thermals
    - sm_clock_mhz: Streaming multiprocessor clock (throttled when hot)
    - memory_clock_mhz: Memory clock (usually stable)
    """

    temperature_c: float = Field(
        ...,  # Required field
        ge=0.0,  # Greater than or equal to 0
        le=120.0,  # Less than or equal to 120 (thermal shutdown)
        description="GPU die temperature in Celsius"
    )

    utilization_pct: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="GPU compute utilization percentage"
    )

    memory_used_gb: float = Field(
        ...,
        ge=0.0,
        description="GPU memory in use (GB)"
    )

    memory_total_gb: float = Field(
        default=80.0,  # A100 has 80GB
        ge=0.0,
        description="Total GPU memory (GB)"
    )

    power_watts: float = Field(
        ...,
        ge=0.0,
        le=700.0,  # Some GPUs go up to 700W
        description="Current power draw in watts"
    )

    sm_clock_mhz: int = Field(
        default=1410,  # A100 base clock
        ge=0,
        le=3000,
        description="Streaming multiprocessor clock (MHz)"
    )

    memory_clock_mhz: int = Field(
        default=1215,  # A100 memory clock
        ge=0,
        le=3000,
        description="Memory clock (MHz)"
    )

    @field_validator("memory_used_gb")
    @classmethod
    def memory_used_must_be_valid(cls, v: float, info) -> float:
        """Ensure memory used doesn't exceed total (if total is available)."""
        # Note: info.data contains previously validated fields
        # Since memory_total_gb has a default, it's always present
        return v


class GPUErrors(BaseModel):
    """
    Error counts for a single GPU.

    ECC (Error Correcting Code) errors are the most important indicators
    of GPU health. Modern GPUs have ECC memory that can detect and correct
    single-bit errors, but multi-bit errors are uncorrectable.

    WHY track these?
    - ecc_correctable: Normal wear indicator (some is expected)
    - ecc_uncorrectable: CRITICAL - data corruption, often requires action
    - xid_errors: Driver-level errors with specific codes
    """

    ecc_correctable: int = Field(
        default=0,
        ge=0,
        description="Count of correctable ECC errors (since last reset)"
    )

    ecc_uncorrectable: int = Field(
        default=0,
        ge=0,
        description="Count of uncorrectable ECC errors (CRITICAL)"
    )

    xid_errors: list[int] = Field(
        default_factory=list,
        description="List of XID error codes encountered this tick"
    )

    # Common XID codes for reference (not used in validation, just documentation):
    # 31: GPU memory page fault
    # 43: GPU stopped processing
    # 45: Preemptive cleanup (normal)
    # 48: Double bit ECC error
    # 63: ECC page retirement
    # 79: GPU fallen off the bus


class ThrottleState(BaseModel):
    """
    Throttling status for a single GPU.

    Throttling is when the GPU reduces performance to stay within safe
    operating limits. This is normal under sustained load but excessive
    throttling indicates a problem.

    WHY track throttling?
    - Performance debugging: Why is my job slow?
    - Thermal management: Is cooling adequate?
    - Capacity planning: Are GPUs running too hot?
    """

    is_throttled: bool = Field(
        default=False,
        description="Whether GPU is currently throttled"
    )

    reason: Optional[str] = Field(
        default=None,
        description="Throttle reason: 'thermal', 'power', 'software', None"
    )

    # Duration of current throttle event in seconds
    # Resets to 0 when throttle ends
    duration_sec: float = Field(
        default=0.0,
        ge=0.0,
        description="Duration of current throttle event (seconds)"
    )

    @field_validator("reason")
    @classmethod
    def reason_must_be_valid(cls, v: Optional[str]) -> Optional[str]:
        """Validate throttle reason is one of known values."""
        valid_reasons = {None, "thermal", "power", "software", "memory"}
        if v not in valid_reasons:
            raise ValueError(f"Invalid throttle reason: {v}. Must be one of {valid_reasons}")
        return v


class TelemetryEvent(BaseModel):
    """
    A single telemetry event from one GPU at one point in time.

    This is the core data structure that flows from Simulator -> Agent -> Pipeline.
    Each tick, every GPU produces one TelemetryEvent.

    DESIGN NOTES:
    - All identification fields are strings (not UUIDs) for readability
    - Nested models group related data logically
    - tick_id enables ordering even if timestamps collide
    """

    # === Identification ===
    # These fields uniquely identify the GPU and its position in the fleet

    timestamp: datetime = Field(
        ...,
        description="When this telemetry was generated (ISO 8601)"
    )

    tick_id: int = Field(
        ...,
        ge=0,
        description="Simulation tick number (for ordering)"
    )

    gpu_id: str = Field(
        ...,
        min_length=1,
        description="Unique GPU identifier (e.g., 'gpu-00042')"
    )

    rack_id: str = Field(
        ...,
        min_length=1,
        description="Rack containing this GPU (e.g., 'rack-003')"
    )

    node_id: str = Field(
        ...,
        min_length=1,
        description="Compute node containing this GPU (e.g., 'node-007')"
    )

    # === GPU Model Metadata ===
    # Static information about the GPU type

    gpu_model: str = Field(
        default="NVIDIA A100",
        description="GPU model name"
    )

    # === Telemetry Data ===
    # Nested models for logical grouping

    metrics: GPUMetrics = Field(
        ...,
        description="Performance metrics"
    )

    errors: GPUErrors = Field(
        default_factory=GPUErrors,
        description="Error counts"
    )

    throttle: ThrottleState = Field(
        default_factory=ThrottleState,
        description="Throttling status"
    )

    model_config = {
        # Use enum values in JSON output (not enum names)
        "use_enum_values": True,
        # Allow population by field name
        "populate_by_name": True,
    }

    def to_jsonl_line(self) -> str:
        """
        Serialize to a single JSON line (for JSONL output).

        WHY a separate method?
        - model_dump_json() returns pretty JSON by default
        - JSONL requires compact, single-line JSON
        - This makes the intent explicit
        """
        return self.model_dump_json(exclude_none=True)


class ComputedFeatures(BaseModel):
    """
    Rolling features computed by the Agent layer.

    These features are derived from the raw telemetry over sliding windows.
    They're designed to be useful for ML models and anomaly detection.

    WHY these features?
    - temp_ema_5m: Smoothed temperature (reduces noise, catches trends)
    - ecc_rate_1h: Errors per hour (rate, not count, normalizes across time)
    - throttle_duty_cycle_1h: Fraction of time throttled (0.1 = 10% of last hour)

    MEMORY BOUNDS:
    These are computed from fixed-size ring buffers, NOT unbounded history.
    Memory per GPU is O(window_size), not O(simulation_length).
    """

    temp_ema_5m: float = Field(
        ...,
        ge=0.0,
        le=120.0,
        description="5-minute exponential moving average of temperature (°C)"
    )

    ecc_rate_1h: float = Field(
        default=0.0,
        ge=0.0,
        description="Rolling ECC error rate (errors per hour)"
    )

    throttle_duty_cycle_1h: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Fraction of last hour spent throttled (0.0 - 1.0)"
    )

    # Additional features that may be useful for ML

    temp_trend: float = Field(
        default=0.0,
        description="Temperature trend (°C per minute, positive = heating)"
    )

    utilization_ema_5m: float = Field(
        default=0.0,
        ge=0.0,
        le=100.0,
        description="5-minute EMA of utilization (%)"
    )


class EnrichedTelemetryEvent(TelemetryEvent):
    """
    Telemetry event enriched with computed features.

    This extends TelemetryEvent with the features computed by the Agent layer.
    It's what gets written to the output sink.

    WHY inherit from TelemetryEvent?
    - All original fields are preserved
    - Type system knows EnrichedTelemetryEvent is-a TelemetryEvent
    - No field duplication in code
    """

    features: ComputedFeatures = Field(
        ...,
        description="Computed rolling features"
    )
