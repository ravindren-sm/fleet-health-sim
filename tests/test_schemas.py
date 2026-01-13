# =============================================================================
# Tests for Telemetry Schemas
# =============================================================================
# These tests verify that:
# - Pydantic models validate input correctly
# - Invalid values are rejected with clear errors
# - JSON serialization works as expected
# =============================================================================

import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from fleet_health_sim.schemas.telemetry import (
    GPUMetrics,
    GPUErrors,
    ThrottleState,
    TelemetryEvent,
    EnrichedTelemetryEvent,
    ComputedFeatures,
)


class TestGPUMetrics:
    """Tests for GPUMetrics schema validation."""

    def test_valid_metrics(self):
        """Test that valid metrics are accepted."""
        metrics = GPUMetrics(
            temperature_c=72.5,
            utilization_pct=85.0,
            memory_used_gb=38.2,
            power_watts=285.0,
        )
        assert metrics.temperature_c == 72.5
        assert metrics.utilization_pct == 85.0
        assert metrics.memory_used_gb == 38.2
        assert metrics.power_watts == 285.0
        # Check defaults
        assert metrics.memory_total_gb == 80.0
        assert metrics.sm_clock_mhz == 1410

    def test_temperature_bounds(self):
        """Test temperature validation bounds."""
        # Valid min
        GPUMetrics(temperature_c=0.0, utilization_pct=0, memory_used_gb=0, power_watts=0)
        # Valid max
        GPUMetrics(temperature_c=120.0, utilization_pct=0, memory_used_gb=0, power_watts=0)

        # Invalid: too low
        with pytest.raises(ValidationError) as exc_info:
            GPUMetrics(temperature_c=-1.0, utilization_pct=0, memory_used_gb=0, power_watts=0)
        assert "temperature_c" in str(exc_info.value)

        # Invalid: too high
        with pytest.raises(ValidationError) as exc_info:
            GPUMetrics(temperature_c=121.0, utilization_pct=0, memory_used_gb=0, power_watts=0)
        assert "temperature_c" in str(exc_info.value)

    def test_utilization_bounds(self):
        """Test utilization validation bounds."""
        # Valid range
        GPUMetrics(temperature_c=50, utilization_pct=0.0, memory_used_gb=0, power_watts=0)
        GPUMetrics(temperature_c=50, utilization_pct=100.0, memory_used_gb=0, power_watts=0)

        # Invalid: negative
        with pytest.raises(ValidationError):
            GPUMetrics(temperature_c=50, utilization_pct=-1.0, memory_used_gb=0, power_watts=0)

        # Invalid: over 100
        with pytest.raises(ValidationError):
            GPUMetrics(temperature_c=50, utilization_pct=101.0, memory_used_gb=0, power_watts=0)


class TestGPUErrors:
    """Tests for GPUErrors schema."""

    def test_default_values(self):
        """Test that errors default to zero/empty."""
        errors = GPUErrors()
        assert errors.ecc_correctable == 0
        assert errors.ecc_uncorrectable == 0
        assert errors.xid_errors == []

    def test_xid_errors_list(self):
        """Test XID errors list handling."""
        errors = GPUErrors(xid_errors=[48, 63, 79])
        assert errors.xid_errors == [48, 63, 79]

    def test_negative_errors_rejected(self):
        """Test that negative error counts are rejected."""
        with pytest.raises(ValidationError):
            GPUErrors(ecc_correctable=-1)


class TestThrottleState:
    """Tests for ThrottleState schema."""

    def test_not_throttled(self):
        """Test default non-throttled state."""
        state = ThrottleState()
        assert state.is_throttled is False
        assert state.reason is None
        assert state.duration_sec == 0.0

    def test_throttled_thermal(self):
        """Test thermal throttle state."""
        state = ThrottleState(
            is_throttled=True,
            reason="thermal",
            duration_sec=5.5,
        )
        assert state.is_throttled is True
        assert state.reason == "thermal"
        assert state.duration_sec == 5.5

    def test_invalid_reason_rejected(self):
        """Test that invalid throttle reasons are rejected."""
        with pytest.raises(ValidationError) as exc_info:
            ThrottleState(reason="invalid_reason")
        assert "reason" in str(exc_info.value)


class TestTelemetryEvent:
    """Tests for TelemetryEvent schema."""

    def test_complete_event(self):
        """Test creating a complete telemetry event."""
        event = TelemetryEvent(
            timestamp=datetime.now(timezone.utc),
            tick_id=42,
            gpu_id="gpu-00001",
            rack_id="rack-001",
            node_id="node-001-001",
            metrics=GPUMetrics(
                temperature_c=72.5,
                utilization_pct=85.0,
                memory_used_gb=38.2,
                power_watts=285.0,
            ),
        )
        assert event.tick_id == 42
        assert event.gpu_id == "gpu-00001"
        assert event.metrics.temperature_c == 72.5
        # Check defaults
        assert event.errors.ecc_correctable == 0
        assert event.throttle.is_throttled is False

    def test_to_jsonl_line(self):
        """Test JSONL serialization produces valid JSON."""
        event = TelemetryEvent(
            timestamp=datetime(2024, 1, 15, 10, 30, 0, tzinfo=timezone.utc),
            tick_id=1,
            gpu_id="gpu-00001",
            rack_id="rack-001",
            node_id="node-001-001",
            metrics=GPUMetrics(
                temperature_c=72.5,
                utilization_pct=85.0,
                memory_used_gb=38.2,
                power_watts=285.0,
            ),
        )

        line = event.to_jsonl_line()

        # Should be valid JSON
        data = json.loads(line)
        assert data["gpu_id"] == "gpu-00001"
        assert data["tick_id"] == 1
        assert data["metrics"]["temperature_c"] == 72.5

        # Should be single line (no newlines)
        assert "\n" not in line

    def test_empty_gpu_id_rejected(self):
        """Test that empty GPU ID is rejected."""
        with pytest.raises(ValidationError):
            TelemetryEvent(
                timestamp=datetime.now(timezone.utc),
                tick_id=0,
                gpu_id="",  # Empty
                rack_id="rack-001",
                node_id="node-001",
                metrics=GPUMetrics(
                    temperature_c=50, utilization_pct=0,
                    memory_used_gb=0, power_watts=50,
                ),
            )


class TestEnrichedTelemetryEvent:
    """Tests for EnrichedTelemetryEvent with features."""

    def test_enriched_event_with_features(self):
        """Test creating enriched event with computed features."""
        features = ComputedFeatures(
            temp_ema_5m=71.8,
            ecc_rate_1h=0.002,
            throttle_duty_cycle_1h=0.05,
            temp_trend=0.1,
            utilization_ema_5m=80.0,
        )

        event = EnrichedTelemetryEvent(
            timestamp=datetime.now(timezone.utc),
            tick_id=100,
            gpu_id="gpu-00042",
            rack_id="rack-003",
            node_id="node-003-007",
            metrics=GPUMetrics(
                temperature_c=72.5,
                utilization_pct=85.0,
                memory_used_gb=38.2,
                power_watts=285.0,
            ),
            features=features,
        )

        assert event.features.temp_ema_5m == 71.8
        assert event.features.ecc_rate_1h == 0.002

    def test_enriched_event_json_includes_features(self):
        """Test that features are included in JSON output."""
        features = ComputedFeatures(
            temp_ema_5m=71.8,
            ecc_rate_1h=0.0,
            throttle_duty_cycle_1h=0.0,
        )

        event = EnrichedTelemetryEvent(
            timestamp=datetime.now(timezone.utc),
            tick_id=1,
            gpu_id="gpu-00001",
            rack_id="rack-001",
            node_id="node-001-001",
            metrics=GPUMetrics(
                temperature_c=72.5,
                utilization_pct=85.0,
                memory_used_gb=38.2,
                power_watts=285.0,
            ),
            features=features,
        )

        data = json.loads(event.to_jsonl_line())
        assert "features" in data
        assert data["features"]["temp_ema_5m"] == 71.8
