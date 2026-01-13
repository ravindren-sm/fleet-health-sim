# =============================================================================
# Fleet Health Simulator - Schemas Package
# =============================================================================
# This package contains Pydantic models that define the data structures
# used throughout the simulator.
#
# WHY Pydantic?
# - Runtime validation catches errors early with clear messages
# - JSON serialization is built-in (important for JSONL output)
# - Type hints provide IDE support and documentation
# - Model inheritance reduces code duplication
# =============================================================================

from fleet_health_sim.schemas.telemetry import (
    TelemetryEvent,
    EnrichedTelemetryEvent,
    GPUMetrics,
    GPUErrors,
    ThrottleState,
    ComputedFeatures,
)

__all__ = [
    "TelemetryEvent",
    "EnrichedTelemetryEvent",
    "GPUMetrics",
    "GPUErrors",
    "ThrottleState",
    "ComputedFeatures",
]
