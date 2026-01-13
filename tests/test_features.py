# =============================================================================
# Tests for Feature Engineering
# =============================================================================
# These tests verify that:
# - Ring buffer has bounded memory
# - EMA calculations are correct
# - Feature windows don't grow unbounded
# - Features compute correctly
# =============================================================================

import numpy as np
import pytest

from fleet_health_sim.agent.features import RingBuffer, FeatureEngine
from fleet_health_sim.config import FeaturesConfig
from fleet_health_sim.schemas.telemetry import TelemetryEvent, GPUMetrics
from datetime import datetime, timezone


class TestRingBuffer:
    """Tests for the RingBuffer class."""

    def test_buffer_creation(self):
        """Test buffer is created with correct dimensions."""
        buffer = RingBuffer(n_gpus=100, window_size=60)
        assert buffer.data.shape == (100, 60)
        assert buffer.count == 0

    def test_add_values(self):
        """Test adding values to buffer."""
        buffer = RingBuffer(n_gpus=3, window_size=5)

        # Add first batch
        buffer.add(np.array([1.0, 2.0, 3.0]))
        assert buffer.count == 1

        # Add more
        buffer.add(np.array([4.0, 5.0, 6.0]))
        assert buffer.count == 2

    def test_buffer_wraps(self):
        """Test buffer wraps around correctly."""
        buffer = RingBuffer(n_gpus=2, window_size=3)

        # Fill buffer
        buffer.add(np.array([1.0, 1.0]))
        buffer.add(np.array([2.0, 2.0]))
        buffer.add(np.array([3.0, 3.0]))
        assert buffer.count == 3

        # Add one more (should wrap)
        buffer.add(np.array([4.0, 4.0]))
        assert buffer.count == 3  # Still 3 (window size)

        # Check oldest was overwritten
        sums = buffer.sum()
        expected_sum = 2.0 + 3.0 + 4.0  # 1.0 was overwritten
        np.testing.assert_array_almost_equal(sums, [expected_sum, expected_sum])

    def test_mean_calculation(self):
        """Test mean is computed correctly."""
        buffer = RingBuffer(n_gpus=2, window_size=4)

        buffer.add(np.array([2.0, 4.0]))
        buffer.add(np.array([4.0, 8.0]))
        buffer.add(np.array([6.0, 12.0]))
        buffer.add(np.array([8.0, 16.0]))

        means = buffer.mean()
        # GPU 0: mean of [2, 4, 6, 8] = 5.0
        # GPU 1: mean of [4, 8, 12, 16] = 10.0
        np.testing.assert_array_almost_equal(means, [5.0, 10.0])

    def test_partial_window_mean(self):
        """Test mean with partial window (fewer values than window size)."""
        buffer = RingBuffer(n_gpus=2, window_size=10)

        # Only add 3 values
        buffer.add(np.array([3.0, 6.0]))
        buffer.add(np.array([6.0, 12.0]))
        buffer.add(np.array([9.0, 18.0]))

        means = buffer.mean()
        # Should average only the 3 values we added
        np.testing.assert_array_almost_equal(means, [6.0, 12.0])

    def test_memory_bounded(self):
        """Test that memory doesn't grow with more additions."""
        buffer = RingBuffer(n_gpus=100, window_size=60)
        initial_size = buffer.data.nbytes

        # Add lots of values
        for _ in range(1000):
            buffer.add(np.random.randn(100))

        # Memory should be unchanged
        assert buffer.data.nbytes == initial_size


class TestFeatureEngine:
    """Tests for the FeatureEngine class."""

    def _make_event(self, gpu_idx: int, temp: float, util: float, ecc: int = 0, throttled: bool = False):
        """Helper to create a test event."""
        return TelemetryEvent(
            timestamp=datetime.now(timezone.utc),
            tick_id=0,
            gpu_id=f"gpu-{gpu_idx:05d}",
            rack_id="rack-001",
            node_id="node-001-001",
            metrics=GPUMetrics(
                temperature_c=temp,
                utilization_pct=util,
                memory_used_gb=10.0,
                power_watts=200.0,
            ),
        )

    def test_engine_creation(self):
        """Test feature engine can be created."""
        engine = FeatureEngine(n_gpus=100)
        assert engine.n_gpus == 100

    def test_process_events(self):
        """Test processing events produces enriched events."""
        engine = FeatureEngine(n_gpus=3)

        events = [
            self._make_event(0, temp=50.0, util=30.0),
            self._make_event(1, temp=60.0, util=50.0),
            self._make_event(2, temp=70.0, util=70.0),
        ]

        enriched = engine.process(events)

        assert len(enriched) == 3
        assert enriched[0].features is not None
        assert enriched[0].features.temp_ema_5m > 0

    def test_ema_converges(self):
        """Test EMA converges to constant value."""
        engine = FeatureEngine(n_gpus=1, config=FeaturesConfig())

        constant_temp = 75.0

        # Process many events with constant temperature
        for _ in range(100):
            events = [self._make_event(0, temp=constant_temp, util=50.0)]
            enriched = engine.process(events)

        # EMA should converge to constant value
        assert abs(enriched[0].features.temp_ema_5m - constant_temp) < 1.0

    def test_throttle_duty_cycle(self):
        """Test throttle duty cycle calculation."""
        config = FeaturesConfig()
        config.windows.throttle_window = 10  # Small window for testing
        engine = FeatureEngine(n_gpus=1, config=config)

        # Create events - 5 throttled, 5 not throttled
        for i in range(10):
            event = TelemetryEvent(
                timestamp=datetime.now(timezone.utc),
                tick_id=i,
                gpu_id="gpu-00000",
                rack_id="rack-001",
                node_id="node-001-001",
                metrics=GPUMetrics(
                    temperature_c=70.0,
                    utilization_pct=50.0,
                    memory_used_gb=10.0,
                    power_watts=200.0,
                ),
            )
            # Modify throttle state
            if i < 5:
                event.throttle.is_throttled = True
            else:
                event.throttle.is_throttled = False

            enriched = engine.process([event])

        # Duty cycle should be 0.5 (5 throttled out of 10)
        # Allow some tolerance for the calculation
        assert 0.4 <= enriched[0].features.throttle_duty_cycle_1h <= 0.6

    def test_memory_bounded(self):
        """Test that memory usage stays bounded over time."""
        config = FeaturesConfig()
        config.windows.ecc_window = 100
        config.windows.throttle_window = 100

        engine = FeatureEngine(n_gpus=100, config=config)
        initial_memory = engine.get_memory_usage_bytes()

        # Process many events
        for _ in range(500):
            events = [
                self._make_event(i, temp=50.0 + i*0.1, util=30.0)
                for i in range(100)
            ]
            engine.process(events)

        final_memory = engine.get_memory_usage_bytes()

        # Memory should not have grown significantly
        # (Allow 10% tolerance for any overhead)
        assert final_memory <= initial_memory * 1.1

    def test_window_fullness(self):
        """Test window fullness tracking."""
        config = FeaturesConfig()
        config.windows.ecc_window = 100

        engine = FeatureEngine(n_gpus=10, config=config)

        # Initially empty
        fullness = engine.get_window_fullness()
        assert fullness["ecc_buffer"] == 0.0

        # Add some events
        for _ in range(50):
            events = [self._make_event(i, temp=50.0, util=30.0) for i in range(10)]
            engine.process(events)

        # Should be 50% full
        fullness = engine.get_window_fullness()
        assert 0.45 <= fullness["ecc_buffer"] <= 0.55

        # Fill completely
        for _ in range(60):
            events = [self._make_event(i, temp=50.0, util=30.0) for i in range(10)]
            engine.process(events)

        # Should be 100% full
        fullness = engine.get_window_fullness()
        assert fullness["ecc_buffer"] == 1.0
