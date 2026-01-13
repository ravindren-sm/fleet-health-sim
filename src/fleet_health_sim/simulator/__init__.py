# =============================================================================
# Fleet Health Simulator - Simulator Package
# =============================================================================
# This package contains the core simulation logic:
# - Fleet: Creates and manages the simulated GPU fleet with latent parameters
# - SimulationEngine: Generates telemetry using vectorized NumPy operations
#
# WHY separate Fleet and Engine?
# - Fleet manages state (GPU properties, health, etc.)
# - Engine manages process (tick loop, telemetry generation)
# - Separation enables testing each independently
# - Engine can be swapped (e.g., for distributed simulation) without changing Fleet
# =============================================================================

from fleet_health_sim.simulator.fleet import Fleet, GPUState
from fleet_health_sim.simulator.engine import SimulationEngine

__all__ = [
    "Fleet",
    "GPUState",
    "SimulationEngine",
]
