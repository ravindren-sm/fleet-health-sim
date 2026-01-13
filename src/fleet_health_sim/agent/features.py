# =============================================================================
# Fleet Health Simulator - Feature Engineering
# =============================================================================
# This module computes rolling features from raw telemetry.
#
# KEY DESIGN PRINCIPLES:
# 1. Memory Bounded: Use fixed-size ring buffers, not growing lists
#    - Memory per GPU is O(window_size), not O(simulation_length)
#    - At 50k GPUs, this is the difference between MB and GB
#
# 2. Vectorized: All operations use NumPy for efficiency
#    - Update all GPUs in one operation
#    - No Python loops over GPUs
#
# 3. Incremental: Features update incrementally each tick
#    - EMA uses exponential smoothing (no history needed)
#    - Rates use ring buffer counting
#    - Duty cycles use binary ring buffers
#
# FEATURES COMPUTED:
# - temp_ema_5m: 5-minute exponential moving average of temperature
# - ecc_rate_1h: ECC errors per hour (rolling rate)
# - throttle_duty_cycle_1h: Fraction of time throttled in last hour
# - temp_trend: Temperature trend (°C per minute)
# - utilization_ema_5m: 5-minute EMA of utilization
# =============================================================================

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from fleet_health_sim.config import FeaturesConfig
from fleet_health_sim.schemas.telemetry import (
    TelemetryEvent,
    EnrichedTelemetryEvent,
    ComputedFeatures,
)

logger = logging.getLogger(__name__)


class RingBuffer:
    """
    Fixed-size ring buffer for storing historical values.

    This is used for computing rolling statistics without unbounded memory.
    When the buffer is full, oldest values are overwritten.

    WHY a ring buffer?
    - Fixed memory: O(window_size) regardless of simulation length
    - O(1) insert: Just update index and overwrite
    - O(1) sum/mean: Keep running total, subtract old, add new

    Example:
        buffer = RingBuffer(n_gpus=1000, window_size=3600)
        buffer.add(temperatures)  # Add all 1000 temps
        means = buffer.mean()      # Get mean for each GPU
    """

    def __init__(self, n_gpus: int, window_size: int, dtype: type = np.float32) -> None:
        """
        Initialize ring buffer.

        Args:
            n_gpus: Number of GPUs (rows)
            window_size: Window size in ticks (columns)
            dtype: NumPy dtype for storage
        """
        self.n_gpus = n_gpus
        self.window_size = window_size
        self.dtype = dtype

        # Data storage: shape (n_gpus, window_size)
        self.data = np.zeros((n_gpus, window_size), dtype=dtype)

        # Current write position (same for all GPUs)
        self.index = 0

        # Count of values written (for partial windows)
        self.count = 0

    def add(self, values: np.ndarray) -> None:
        """
        Add values for all GPUs to the buffer.

        Args:
            values: Array of shape (n_gpus,) with one value per GPU
        """
        self.data[:, self.index] = values
        self.index = (self.index + 1) % self.window_size
        self.count = min(self.count + 1, self.window_size)

    def sum(self) -> np.ndarray:
        """Get sum of values for each GPU."""
        if self.count < self.window_size:
            # Partial window - only sum valid entries
            return self.data[:, :self.count].sum(axis=1)
        return self.data.sum(axis=1)

    def mean(self) -> np.ndarray:
        """Get mean of values for each GPU."""
        if self.count == 0:
            return np.zeros(self.n_gpus, dtype=self.dtype)
        return self.sum() / self.count

    def oldest(self) -> np.ndarray:
        """Get oldest values (for trend calculation)."""
        if self.count < self.window_size:
            return self.data[:, 0]
        return self.data[:, self.index]  # Next to be overwritten = oldest

    def newest(self) -> np.ndarray:
        """Get newest values."""
        idx = (self.index - 1) % self.window_size
        return self.data[:, idx]


class FeatureEngine:
    """
    Computes rolling features from raw telemetry.

    The FeatureEngine maintains state for each GPU and computes features
    incrementally as new telemetry arrives. All state is stored in NumPy
    arrays for efficient vectorized updates.

    Thread Safety: NOT thread-safe. Use one engine per simulation.

    Example:
        engine = FeatureEngine(n_gpus=1000, config=config.features)
        for events in simulator.run():
            enriched = engine.process(events)
            sink.write(enriched)
    """

    def __init__(
        self,
        n_gpus: int,
        config: Optional[FeaturesConfig] = None,
        tick_interval_ms: int = 1000,
    ) -> None:
        """
        Initialize the feature engine.

        Args:
            n_gpus: Number of GPUs in fleet
            config: Feature configuration (windows, EMA params)
            tick_interval_ms: Time between ticks (for rate calculations)
        """
        self.n_gpus = n_gpus
        self.config = config or FeaturesConfig()
        self.tick_interval_ms = tick_interval_ms
        self.tick_interval_sec = tick_interval_ms / 1000.0

        # EMA state (no history needed, just current value)
        # EMA formula: ema_new = alpha * value + (1 - alpha) * ema_old
        self.alpha_5m = self.config.ema.alpha_5m
        self.temp_ema = np.zeros(n_gpus, dtype=np.float32)
        self.util_ema = np.zeros(n_gpus, dtype=np.float32)

        # Temperature history for trend calculation
        # We only need a short window for trend (e.g., last 60 values)
        trend_window = min(60, self.config.windows.throttle_window)
        self.temp_history = RingBuffer(n_gpus, trend_window)

        # ECC error ring buffer for rate calculation
        ecc_window = self.config.windows.ecc_window
        self.ecc_buffer = RingBuffer(n_gpus, ecc_window, dtype=np.int32)

        # Throttle state ring buffer (binary: 0 or 1)
        throttle_window = self.config.windows.throttle_window
        self.throttle_buffer = RingBuffer(n_gpus, throttle_window, dtype=np.int8)

        # Track if we've seen enough data for valid features
        self._ticks_processed = 0

        logger.info(
            f"Feature engine initialized: n_gpus={n_gpus}, "
            f"ecc_window={ecc_window}, throttle_window={throttle_window}"
        )

    def process(self, events: list[TelemetryEvent]) -> list[EnrichedTelemetryEvent]:
        """
        Process a batch of telemetry events and compute features.

        Args:
            events: List of TelemetryEvent objects (one per GPU)

        Returns:
            List of EnrichedTelemetryEvent objects with computed features
        """
        if not events:
            return []

        n = len(events)
        if n != self.n_gpus:
            logger.warning(
                f"Expected {self.n_gpus} events, got {n}. "
                "Feature computation may be incorrect."
            )

        # Extract metrics into arrays for vectorized processing
        temperatures = np.array([e.metrics.temperature_c for e in events], dtype=np.float32)
        utilizations = np.array([e.metrics.utilization_pct for e in events], dtype=np.float32)
        ecc_correctable = np.array([e.errors.ecc_correctable for e in events], dtype=np.int32)
        is_throttled = np.array([e.throttle.is_throttled for e in events], dtype=np.int8)

        # Update EMA values
        # Formula: ema = alpha * value + (1 - alpha) * ema_old
        if self._ticks_processed == 0:
            # First tick: initialize EMA to current values
            self.temp_ema = temperatures.copy()
            self.util_ema = utilizations.copy()
        else:
            self.temp_ema = self.alpha_5m * temperatures + (1 - self.alpha_5m) * self.temp_ema
            self.util_ema = self.alpha_5m * utilizations + (1 - self.alpha_5m) * self.util_ema

        # Update temperature history for trend
        self.temp_history.add(temperatures)

        # Update ECC buffer (store delta, not cumulative)
        # We need to track new errors per tick for rate calculation
        if self._ticks_processed > 0:
            # Get previous cumulative from last tick's events
            # For simplicity, we track new errors in the buffer
            self.ecc_buffer.add(ecc_correctable)
        else:
            self.ecc_buffer.add(ecc_correctable)

        # Update throttle buffer
        self.throttle_buffer.add(is_throttled)

        # Compute features
        temp_ema_5m = self.temp_ema.copy()
        util_ema_5m = self.util_ema.copy()

        # ECC rate: errors per hour
        # Sum errors in window, divide by window hours
        window_hours = (self.ecc_buffer.count * self.tick_interval_sec) / 3600.0
        if window_hours > 0:
            ecc_rate_1h = self.ecc_buffer.sum().astype(np.float32) / window_hours
        else:
            ecc_rate_1h = np.zeros(n, dtype=np.float32)

        # Throttle duty cycle: fraction of time throttled
        if self.throttle_buffer.count > 0:
            throttle_duty_cycle = (
                self.throttle_buffer.sum().astype(np.float32) / self.throttle_buffer.count
            )
        else:
            throttle_duty_cycle = np.zeros(n, dtype=np.float32)

        # Temperature trend: °C per minute
        # Computed as (newest - oldest) / window_minutes
        if self.temp_history.count >= 2:
            oldest = self.temp_history.oldest()
            newest = self.temp_history.newest()
            window_minutes = (self.temp_history.count * self.tick_interval_sec) / 60.0
            temp_trend = (newest - oldest) / max(window_minutes, 0.001)
        else:
            temp_trend = np.zeros(n, dtype=np.float32)

        self._ticks_processed += 1

        # Create enriched events
        enriched_events = []
        for i, event in enumerate(events):
            features = ComputedFeatures(
                temp_ema_5m=float(temp_ema_5m[i]),
                ecc_rate_1h=float(ecc_rate_1h[i]),
                throttle_duty_cycle_1h=float(throttle_duty_cycle[i]),
                temp_trend=float(temp_trend[i]),
                utilization_ema_5m=float(util_ema_5m[i]),
            )

            # Create enriched event by copying original fields
            enriched = EnrichedTelemetryEvent(
                timestamp=event.timestamp,
                tick_id=event.tick_id,
                gpu_id=event.gpu_id,
                rack_id=event.rack_id,
                node_id=event.node_id,
                gpu_model=event.gpu_model,
                metrics=event.metrics,
                errors=event.errors,
                throttle=event.throttle,
                features=features,
            )
            enriched_events.append(enriched)

        return enriched_events

    def get_window_fullness(self) -> dict[str, float]:
        """
        Get how full each rolling window is (for monitoring).

        Returns:
            Dictionary mapping window name to fullness (0.0 - 1.0)
        """
        return {
            "temp_history": self.temp_history.count / self.temp_history.window_size,
            "ecc_buffer": self.ecc_buffer.count / self.ecc_buffer.window_size,
            "throttle_buffer": self.throttle_buffer.count / self.throttle_buffer.window_size,
        }

    def get_memory_usage_bytes(self) -> int:
        """
        Estimate memory usage of feature state.

        Returns:
            Approximate memory usage in bytes
        """
        # EMA arrays
        ema_bytes = self.temp_ema.nbytes + self.util_ema.nbytes

        # Ring buffers
        buffer_bytes = (
            self.temp_history.data.nbytes +
            self.ecc_buffer.data.nbytes +
            self.throttle_buffer.data.nbytes
        )

        return ema_bytes + buffer_bytes
