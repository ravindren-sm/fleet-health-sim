# =============================================================================
# Tests for Simulator Components
# =============================================================================
# These tests verify that:
# - Fleet initialization creates correct structure
# - Latent parameters are sampled from distributions
# - Simulation is deterministic with same seed
# - Telemetry events have expected structure
# =============================================================================

import numpy as np
import pytest

from fleet_health_sim.config import FleetConfig, SimulatorConfig, LatentParamsConfig
from fleet_health_sim.simulator.fleet import Fleet
from fleet_health_sim.simulator.engine import SimulationEngine


class TestFleet:
    """Tests for Fleet initialization and structure."""

    def test_fleet_creation(self):
        """Test basic fleet creation."""
        config = FleetConfig(total_gpus=100, racks=4, gpus_per_node=8)
        fleet = Fleet(config, seed=42)

        assert fleet.n_gpus == 100
        assert fleet.n_racks == 4
        assert fleet.gpus_per_node == 8

    def test_gpu_identifiers(self):
        """Test GPU ID generation."""
        config = FleetConfig(total_gpus=10, racks=2, gpus_per_node=4)
        fleet = Fleet(config, seed=42)

        assert fleet.get_gpu_id(0) == "gpu-00000"
        assert fleet.get_gpu_id(9) == "gpu-00009"

    def test_rack_assignment(self):
        """Test GPUs are distributed across racks."""
        config = FleetConfig(total_gpus=100, racks=4, gpus_per_node=8)
        fleet = Fleet(config, seed=42)

        # Check rack distribution
        rack_counts = np.bincount(fleet.rack_indices, minlength=4)
        assert len(rack_counts) == 4
        # Each rack should have ~25 GPUs
        assert all(count >= 20 for count in rack_counts)

    def test_latent_params_health_range(self):
        """Test health scores are in valid range."""
        config = FleetConfig(total_gpus=1000, racks=10, gpus_per_node=8)
        fleet = Fleet(config, seed=42)

        assert fleet.health_score.min() >= 0.0
        assert fleet.health_score.max() <= 1.0

    def test_latent_params_thermal_resistance(self):
        """Test thermal resistance is in expected range."""
        config = FleetConfig(total_gpus=1000, racks=10, gpus_per_node=8)
        fleet = Fleet(config, seed=42)

        # Should be centered around 1.0
        assert 0.9 < fleet.thermal_resistance.mean() < 1.1
        # Should have some variance
        assert fleet.thermal_resistance.std() > 0.05

    def test_deterministic_with_seed(self):
        """Test that same seed produces identical fleet."""
        config = FleetConfig(total_gpus=100, racks=4, gpus_per_node=8)

        fleet1 = Fleet(config, seed=42)
        fleet2 = Fleet(config, seed=42)

        np.testing.assert_array_equal(fleet1.health_score, fleet2.health_score)
        np.testing.assert_array_equal(fleet1.thermal_resistance, fleet2.thermal_resistance)

    def test_different_seeds_differ(self):
        """Test that different seeds produce different fleets."""
        config = FleetConfig(total_gpus=100, racks=4, gpus_per_node=8)

        fleet1 = Fleet(config, seed=42)
        fleet2 = Fleet(config, seed=123)

        # Should be different
        assert not np.allclose(fleet1.health_score, fleet2.health_score)


class TestSimulationEngine:
    """Tests for SimulationEngine."""

    @pytest.fixture
    def small_config(self):
        """Create a small configuration for testing."""
        return SimulatorConfig(
            fleet=FleetConfig(total_gpus=10, racks=2, gpus_per_node=4),
        )

    def test_engine_creation(self, small_config):
        """Test engine can be created."""
        fleet = Fleet(small_config.fleet, seed=42)
        engine = SimulationEngine(small_config, fleet)

        assert engine.current_tick == 0

    def test_single_tick_generates_events(self, small_config):
        """Test that a tick generates events for all GPUs."""
        small_config.simulation.ticks = 1
        small_config.simulation.realtime = False

        fleet = Fleet(small_config.fleet, seed=42)
        engine = SimulationEngine(small_config, fleet)

        events_list = list(engine.run())
        assert len(events_list) == 1

        events = events_list[0]
        assert len(events) == 10  # 10 GPUs

    def test_events_have_correct_structure(self, small_config):
        """Test events have all required fields."""
        small_config.simulation.ticks = 1
        small_config.simulation.realtime = False

        fleet = Fleet(small_config.fleet, seed=42)
        engine = SimulationEngine(small_config, fleet)

        for events in engine.run():
            for event in events:
                # Check required fields exist
                assert event.timestamp is not None
                assert event.tick_id >= 0
                assert event.gpu_id.startswith("gpu-")
                assert event.rack_id.startswith("rack-")
                assert event.node_id.startswith("node-")

                # Check metrics are in valid ranges
                assert 0 <= event.metrics.temperature_c <= 120
                assert 0 <= event.metrics.utilization_pct <= 100
                assert event.metrics.memory_used_gb >= 0
                assert event.metrics.power_watts >= 0

    def test_deterministic_simulation(self, small_config):
        """Test that same seed produces identical telemetry."""
        small_config.simulation.ticks = 5
        small_config.simulation.realtime = False

        # Run twice with same seed
        fleet1 = Fleet(small_config.fleet, seed=42)
        engine1 = SimulationEngine(small_config, fleet1)
        events1 = list(engine1.run())

        fleet2 = Fleet(small_config.fleet, seed=42)
        engine2 = SimulationEngine(small_config, fleet2)
        events2 = list(engine2.run())

        # Compare temperatures across all ticks
        for tick_events1, tick_events2 in zip(events1, events2):
            for e1, e2 in zip(tick_events1, tick_events2):
                assert e1.gpu_id == e2.gpu_id
                assert e1.metrics.temperature_c == e2.metrics.temperature_c
                assert e1.metrics.utilization_pct == e2.metrics.utilization_pct

    def test_temperature_increases_with_utilization(self):
        """Test that high utilization correlates with high temperature."""
        config = SimulatorConfig(
            fleet=FleetConfig(total_gpus=100, racks=4, gpus_per_node=8),
        )
        config.simulation.ticks = 100
        config.simulation.realtime = False

        fleet = Fleet(config.fleet, seed=42)
        engine = SimulationEngine(config, fleet)

        temps_at_low_util = []
        temps_at_high_util = []

        for events in engine.run():
            for event in events:
                if event.metrics.utilization_pct < 20:
                    temps_at_low_util.append(event.metrics.temperature_c)
                elif event.metrics.utilization_pct > 80:
                    temps_at_high_util.append(event.metrics.temperature_c)

        # Skip if not enough samples
        if len(temps_at_low_util) > 10 and len(temps_at_high_util) > 10:
            avg_low = np.mean(temps_at_low_util)
            avg_high = np.mean(temps_at_high_util)
            # High util should have higher temps
            assert avg_high > avg_low

    def test_stats_tracking(self, small_config):
        """Test that engine tracks statistics."""
        small_config.simulation.ticks = 5
        small_config.simulation.realtime = False

        fleet = Fleet(small_config.fleet, seed=42)
        engine = SimulationEngine(small_config, fleet)

        # Consume all events
        list(engine.run())

        stats = engine.get_stats()
        assert stats["tick"] == 5
        assert "avg_temp" in stats
        assert "throttled_count" in stats
        assert "total_ecc_correctable" in stats
