# =============================================================================
# Fleet Health Simulator - Agent Package
# =============================================================================
# This package contains the feature engineering logic.
#
# The "Agent" layer sits between the Simulator and Pipeline:
# - Receives raw TelemetryEvents from Simulator
# - Computes rolling features (EMA, rates, duty cycles)
# - Produces EnrichedTelemetryEvents for Pipeline
#
# WHY call it "Agent"?
# In production ML systems, the component that processes raw data into
# features is often called an "agent" or "feature store". This naming
# preserves the boundary concept for when you add real ML agents later.
# =============================================================================

from fleet_health_sim.agent.features import FeatureEngine

__all__ = [
    "FeatureEngine",
]
