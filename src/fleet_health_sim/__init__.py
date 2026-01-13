# =============================================================================
# Fleet Health Simulator
# =============================================================================
# A GPU fleet health monitoring simulator for learning and iteration.
#
# This package simulates realistic telemetry from a fleet of GPUs, including:
# - Temperature, utilization, memory, and power metrics
# - ECC errors and XID events
# - Thermal and power throttling
#
# The simulation uses vectorized NumPy operations for efficiency, allowing
# simulation of up to 50,000 GPUs on a standard laptop.
#
# Quick Start:
#   python -m fleet_health_sim run --config config.yaml
#
# See README.md for full documentation.
# =============================================================================

__version__ = "0.1.0"
__author__ = "Fleet Health Sim Team"

# Public API - these are the main entry points for programmatic use
from fleet_health_sim.config import SimulatorConfig, load_config
from fleet_health_sim.schemas.telemetry import (
    TelemetryEvent,
    EnrichedTelemetryEvent,
    GPUMetrics,
    GPUErrors,
    ThrottleState,
    ComputedFeatures,
)
from fleet_health_sim.simulator.fleet import Fleet
from fleet_health_sim.simulator.engine import SimulationEngine
from fleet_health_sim.agent.features import FeatureEngine
from fleet_health_sim.pipeline.sinks import Sink, JSONLSink

__all__ = [
    # Version
    "__version__",
    # Configuration
    "SimulatorConfig",
    "load_config",
    # Schemas
    "TelemetryEvent",
    "EnrichedTelemetryEvent",
    "GPUMetrics",
    "GPUErrors",
    "ThrottleState",
    "ComputedFeatures",
    # Simulator
    "Fleet",
    "SimulationEngine",
    # Agent
    "FeatureEngine",
    # Pipeline
    "Sink",
    "JSONLSink",
]
