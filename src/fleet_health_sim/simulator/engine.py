# =============================================================================
# Fleet Health Simulator - Simulation Engine
# =============================================================================
# This module generates telemetry events using vectorized NumPy operations.
#
# KEY DESIGN DECISIONS:
# 1. Vectorized Operations: All per-GPU calculations use NumPy broadcasting
#    - No Python loops over GPUs
#    - Single tick processes entire fleet in one NumPy call
#
# 2. Realistic Workload Patterns: Utilization follows patterns that mimic
#    real workloads (bursts, steady state, idle periods)
#
# 3. Correlated Metrics: Temperature depends on utilization, errors depend
#    on health, etc. This creates realistic relationships in the data.
#
# 4. Deterministic: Same seed produces identical telemetry sequence
# =============================================================================

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Iterator, Optional

import numpy as np

from fleet_health_sim.config import SimulatorConfig
from fleet_health_sim.schemas.telemetry import (
    TelemetryEvent,
    GPUMetrics,
    GPUErrors,
    ThrottleState,
)
from fleet_health_sim.simulator.fleet import Fleet

logger = logging.getLogger(__name__)


class SimulationEngine:
    """
    Generates GPU telemetry events using vectorized simulation.

    The engine runs a tick-based simulation where each tick:
    1. Updates workload (utilization) for all GPUs
    2. Computes temperatures based on utilization and thermal resistance
    3. Determines throttling based on temperature
    4. Generates errors based on health and susceptibility
    5. Produces TelemetryEvent objects for each GPU

    Thread Safety: NOT thread-safe. Use one engine per simulation.

    Example:
        config = SimulatorConfig(...)
        fleet = Fleet(config.fleet, seed=config.simulation.seed)
        engine = SimulationEngine(config, fleet)

        for events in engine.run():
            process(events)  # List of TelemetryEvents for this tick
    """

    def __init__(self, config: SimulatorConfig, fleet: Fleet) -> None:
        """
        Initialize the simulation engine.

        Args:
            config: Full simulator configuration
            fleet: Initialized Fleet instance
        """
        self.config = config
        self.fleet = fleet
        self.sim_config = config.simulation

        # Simulation state
        self.current_tick = 0
        self._start_time: Optional[float] = None

        # Cached config values for fast access in hot loop
        self._tick_interval_sec = self.sim_config.tick_interval_ms / 1000.0
        self._base_temp = self.sim_config.base_temperature_c
        self._throttle_temp = self.sim_config.throttle_temperature_c
        self._realtime = self.sim_config.realtime

        # Workload state (for generating realistic patterns)
        # Each GPU has a "target utilization" that it trends toward
        self._target_utilization = np.zeros(fleet.n_gpus, dtype=np.float32)
        self._workload_phase = np.zeros(fleet.n_gpus, dtype=np.float32)

        logger.info(
            f"Simulation engine initialized: "
            f"tick_interval={self.sim_config.tick_interval_ms}ms, "
            f"total_ticks={self.sim_config.ticks or 'infinite'}, "
            f"realtime={self._realtime}"
        )

    def run(self) -> Iterator[list[TelemetryEvent]]:
        """
        Run the simulation, yielding events for each tick.

        This is a generator that produces batches of TelemetryEvents.
        Each batch contains one event per GPU in the fleet.

        Yields:
            List of TelemetryEvent objects (one per GPU) for each tick

        Example:
            for events in engine.run():
                for event in events:
                    sink.write(event)
        """
        self._start_time = time.time()
        total_ticks = self.sim_config.ticks

        logger.info("Starting simulation...")
        logger.info(
            f"Simulating {self.fleet.n_gpus} GPUs, "
            f"target: {total_ticks if total_ticks > 0 else 'infinite'} ticks"
        )

        while total_ticks == 0 or self.current_tick < total_ticks:
            tick_start = time.time()

            # Generate events for this tick
            events = self._simulate_tick()
            self.current_tick += 1

            yield events

            # Real-time pacing (if enabled)
            if self._realtime:
                elapsed = time.time() - tick_start
                sleep_time = self._tick_interval_sec - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
                elif elapsed > self._tick_interval_sec * 1.5:
                    logger.warning(
                        f"Tick {self.current_tick} took {elapsed*1000:.1f}ms, "
                        f"exceeds target {self.sim_config.tick_interval_ms}ms"
                    )

        elapsed_total = time.time() - self._start_time
        logger.info(
            f"Simulation complete: {self.current_tick} ticks in {elapsed_total:.1f}s "
            f"({self.current_tick/elapsed_total:.1f} ticks/sec)"
        )

    def _simulate_tick(self) -> list[TelemetryEvent]:
        """
        Simulate one tick and generate telemetry events.

        This is the core simulation logic. All operations are vectorized
        to process the entire fleet efficiently.

        Returns:
            List of TelemetryEvent objects (one per GPU)
        """
        n = self.fleet.n_gpus
        state = self.fleet.state
        rng = self.fleet.rng

        # 1. Update workload patterns
        self._update_workload()

        # 2. Compute temperatures based on utilization
        # Formula: temp = base + (utilization * load_factor) / thermal_resistance + noise
        load_factor = 50.0  # Max temp increase at 100% util
        load_temp = (state.utilizations / 100.0) * load_factor
        thermal_temp = load_temp / self.fleet.thermal_resistance
        noise = rng.normal(0, 1, n).astype(np.float32)
        state.temperatures = self._base_temp + thermal_temp + noise
        state.temperatures = np.clip(state.temperatures, 20, 110)

        # 3. Compute power based on utilization
        # Idle power ~50W, max power ~400W for A100
        idle_power = 50.0
        max_power = 400.0
        power_range = max_power - idle_power
        state.power_draw = idle_power + (state.utilizations / 100.0) * power_range
        state.power_draw += rng.normal(0, 10, n).astype(np.float32)
        state.power_draw = np.clip(state.power_draw, 40, 450)

        # 4. Update memory usage (random walk with mean reversion)
        # Memory tends to stay stable but occasionally spikes
        memory_target = 40.0 * (state.utilizations / 100.0)  # Target based on util
        memory_diff = memory_target - state.memory_used
        state.memory_used += 0.1 * memory_diff + rng.normal(0, 0.5, n).astype(np.float32)
        state.memory_used = np.clip(state.memory_used, 0.5, 79.5)

        # 5. Determine throttling
        was_throttled = state.is_throttled.copy()
        state.is_throttled = state.temperatures > self._throttle_temp

        # Update throttle duration
        state.throttle_duration = np.where(
            state.is_throttled,
            np.where(
                was_throttled,
                state.throttle_duration + self._tick_interval_sec,
                self._tick_interval_sec,
            ),
            0.0,
        )

        # 6. Generate errors based on health and susceptibility
        # Base error rate is low, increased by poor health and high susceptibility
        new_correctable, new_uncorrectable, xid_events = self._generate_errors()

        # Accumulate error counts
        state.ecc_correctable += new_correctable
        state.ecc_uncorrectable += new_uncorrectable

        # 7. Age GPUs (degrade health over time)
        state.current_health -= self.fleet.aging_rate
        state.current_health = np.clip(state.current_health, 0.0, 1.0)

        # 8. Generate TelemetryEvent objects
        timestamp = datetime.now(timezone.utc)
        events = self._create_events(timestamp, new_correctable, new_uncorrectable, xid_events)

        return events

    def _update_workload(self) -> None:
        """
        Update GPU workload (utilization) with realistic patterns.

        We simulate workload as having:
        - Target utilization that changes occasionally (job starts/stops)
        - Actual utilization that trends toward target with noise
        - Phase-based variation (some GPUs in burst, others idle)
        """
        n = self.fleet.n_gpus
        state = self.fleet.state
        rng = self.fleet.rng

        # Occasionally change target utilization (simulates job changes)
        # 1% chance per GPU per tick to change target
        change_mask = rng.random(n) < 0.01
        new_targets = rng.choice([0, 30, 60, 80, 95, 100], size=n, p=[0.1, 0.1, 0.2, 0.3, 0.2, 0.1])
        self._target_utilization = np.where(change_mask, new_targets, self._target_utilization)

        # Move utilization toward target with some inertia
        diff = self._target_utilization - state.utilizations
        change_rate = 0.1  # How fast utilization changes (0-1)
        state.utilizations += change_rate * diff

        # Add noise for realistic fluctuation
        state.utilizations += rng.normal(0, 2, n).astype(np.float32)
        state.utilizations = np.clip(state.utilizations, 0, 100)

    def _generate_errors(self) -> tuple[np.ndarray, np.ndarray, list[list[int]]]:
        """
        Generate ECC errors and XID events based on GPU health.

        Error generation uses Poisson distribution with rate determined by:
        - Base error rate (very low for healthy GPUs)
        - Health score (lower health = more errors)
        - Error susceptibility (multiplier from latent params)
        - Temperature (hotter = more errors)

        Returns:
            Tuple of (correctable_errors, uncorrectable_errors, xid_events_per_gpu)
        """
        n = self.fleet.n_gpus
        state = self.fleet.state
        rng = self.fleet.rng

        # Base error rate (errors per tick at perfect health)
        base_rate_correctable = 0.001  # 0.1% chance per tick
        base_rate_uncorrectable = 0.00001  # 0.001% chance per tick

        # Modify rate based on health (lower health = more errors)
        health_factor = 1.0 + (1.0 - state.current_health) * 10.0  # Up to 10x at health=0

        # Modify rate based on susceptibility
        susceptibility = self.fleet.error_susceptibility

        # Modify rate based on temperature (hot = more errors)
        temp_factor = 1.0 + np.maximum(0, (state.temperatures - 70) / 30.0)  # >70C increases errors

        # Combined error rate
        rate_correctable = base_rate_correctable * health_factor * susceptibility * temp_factor
        rate_uncorrectable = base_rate_uncorrectable * health_factor * susceptibility * temp_factor

        # Sample from Poisson distribution
        new_correctable = rng.poisson(rate_correctable).astype(np.int32)
        new_uncorrectable = rng.poisson(rate_uncorrectable).astype(np.int32)

        # Generate XID events for GPUs with uncorrectable errors
        # XID codes: 48 (double-bit ECC), 63 (ECC page retirement), 79 (fallen off bus)
        xid_codes = [48, 63, 79]
        xid_events: list[list[int]] = []
        for i in range(n):
            if new_uncorrectable[i] > 0:
                # Choose XID code based on severity
                xid = rng.choice(xid_codes, size=int(new_uncorrectable[i])).tolist()
                xid_events.append(xid)
            else:
                xid_events.append([])

        return new_correctable, new_uncorrectable, xid_events

    def _create_events(
        self,
        timestamp: datetime,
        new_correctable: np.ndarray,
        new_uncorrectable: np.ndarray,
        xid_events: list[list[int]],
    ) -> list[TelemetryEvent]:
        """
        Create TelemetryEvent objects from current state.

        This converts the vectorized NumPy state into individual Pydantic
        model instances for output.

        Note: This is the slowest part of the simulation due to Python object
        creation overhead. For maximum performance, consider batch serialization.
        """
        state = self.fleet.state
        events = []

        for i in range(self.fleet.n_gpus):
            # Create nested models
            metrics = GPUMetrics(
                temperature_c=float(state.temperatures[i]),
                utilization_pct=float(state.utilizations[i]),
                memory_used_gb=float(state.memory_used[i]),
                memory_total_gb=80.0,  # A100
                power_watts=float(state.power_draw[i]),
            )

            errors = GPUErrors(
                ecc_correctable=int(state.ecc_correctable[i]),
                ecc_uncorrectable=int(state.ecc_uncorrectable[i]),
                xid_errors=xid_events[i],
            )

            throttle_reason = "thermal" if state.is_throttled[i] else None
            throttle = ThrottleState(
                is_throttled=bool(state.is_throttled[i]),
                reason=throttle_reason,
                duration_sec=float(state.throttle_duration[i]),
            )

            event = TelemetryEvent(
                timestamp=timestamp,
                tick_id=self.current_tick,
                gpu_id=self.fleet.get_gpu_id(i),
                rack_id=self.fleet.get_rack_id(i),
                node_id=self.fleet.get_node_id(i),
                gpu_model=self.config.fleet.gpu_model,
                metrics=metrics,
                errors=errors,
                throttle=throttle,
            )
            events.append(event)

        return events

    def get_stats(self) -> dict:
        """
        Get current simulation statistics.

        Returns:
            Dictionary with simulation statistics
        """
        state = self.fleet.state
        return {
            "tick": self.current_tick,
            "avg_temp": float(state.temperatures.mean()),
            "max_temp": float(state.temperatures.max()),
            "avg_util": float(state.utilizations.mean()),
            "throttled_count": int(state.is_throttled.sum()),
            "total_ecc_correctable": int(state.ecc_correctable.sum()),
            "total_ecc_uncorrectable": int(state.ecc_uncorrectable.sum()),
            "avg_health": float(state.current_health.mean()),
        }
