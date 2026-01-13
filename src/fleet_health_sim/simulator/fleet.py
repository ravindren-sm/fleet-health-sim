# =============================================================================
# Fleet Health Simulator - Fleet Management
# =============================================================================
# This module creates and manages the simulated GPU fleet.
#
# KEY CONCEPTS:
# 1. Latent Parameters: Hidden GPU characteristics that affect behavior
#    - health_score: Overall health (0=failing, 1=perfect)
#    - aging_rate: How fast the GPU degrades per tick
#    - thermal_resistance: How well it dissipates heat
#    - error_susceptibility: Multiplier for error rates
#
# 2. Vectorized State: All GPU state is stored in NumPy arrays
#    - Enables batch operations across entire fleet
#    - Memory layout is cache-friendly
#    - No per-GPU objects (would be too slow at 50k scale)
#
# 3. Deterministic: All randomness uses seeded generators
#    - Same seed = same fleet every time
#    - Essential for reproducible experiments
# =============================================================================

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import numpy as np
from numpy.random import Generator

from fleet_health_sim.config import FleetConfig, LatentParamsConfig, DistributionConfig

logger = logging.getLogger(__name__)


@dataclass
class GPUState:
    """
    Mutable state for all GPUs in the fleet.

    All arrays have shape (n_gpus,) where n_gpus is the fleet size.
    This is mutable state that changes each tick (unlike latent params).

    WHY numpy arrays instead of GPU objects?
    - 50,000 Python objects would consume ~500MB+ just for object overhead
    - NumPy arrays are contiguous in memory, cache-efficient
    - Vectorized operations are 100x+ faster than Python loops
    """

    # Current values (updated each tick)
    temperatures: np.ndarray      # Current temp (°C) for each GPU
    utilizations: np.ndarray      # Current utilization (%) for each GPU
    memory_used: np.ndarray       # Current memory usage (GB) for each GPU
    power_draw: np.ndarray        # Current power (W) for each GPU

    # Cumulative error counts (monotonically increasing)
    ecc_correctable: np.ndarray   # Correctable ECC error count
    ecc_uncorrectable: np.ndarray # Uncorrectable ECC error count

    # Throttle state
    is_throttled: np.ndarray      # Boolean: currently throttled?
    throttle_duration: np.ndarray # How long current throttle has lasted (sec)

    # Health tracking
    current_health: np.ndarray    # Current health score (degrades over time)


class Fleet:
    """
    Represents a fleet of simulated GPUs with latent characteristics.

    The Fleet class handles:
    1. Initialization of GPU identifiers and organization (racks, nodes)
    2. Sampling latent parameters from configured distributions
    3. Managing mutable GPU state

    Thread Safety: NOT thread-safe. Use one Fleet per simulation.

    Example:
        config = FleetConfig(total_gpus=1000, racks=10, gpus_per_node=8)
        fleet = Fleet(config, seed=42)
        print(f"Created {fleet.n_gpus} GPUs across {fleet.n_racks} racks")
    """

    def __init__(
        self,
        config: FleetConfig,
        latent_config: Optional[LatentParamsConfig] = None,
        seed: int = 42,
    ) -> None:
        """
        Initialize the GPU fleet.

        Args:
            config: Fleet configuration (size, structure)
            latent_config: Configuration for latent parameter distributions
            seed: Random seed for reproducibility
        """
        self.config = config
        self.latent_config = latent_config or LatentParamsConfig()
        self.seed = seed

        # Create deterministic random generator
        # WHY Generator instead of np.random.seed()?
        # - Generator is the modern NumPy API (>= 1.17)
        # - Allows multiple independent random streams
        # - Cleaner than global random state
        self._rng = np.random.default_rng(seed)

        # Fleet dimensions
        self.n_gpus = config.total_gpus
        self.n_racks = config.racks
        self.gpus_per_node = config.gpus_per_node

        # Derived dimensions
        # GPUs per rack (rounded up to handle uneven distribution)
        self.gpus_per_rack = (self.n_gpus + self.n_racks - 1) // self.n_racks
        # Nodes per rack
        self.nodes_per_rack = (self.gpus_per_rack + self.gpus_per_node - 1) // self.gpus_per_node

        logger.info(
            f"Initializing fleet: {self.n_gpus} GPUs, "
            f"{self.n_racks} racks, {self.gpus_per_node} GPUs/node"
        )

        # Initialize GPU identifiers
        self._init_identifiers()

        # Sample latent parameters from distributions
        self._init_latent_params()

        # Initialize mutable state
        self._init_state()

        # Log fleet health distribution
        self._log_health_summary()

    def _init_identifiers(self) -> None:
        """
        Create unique identifiers for each GPU.

        We store identifiers as NumPy arrays for fast lookup.
        String IDs are generated on-demand from index.
        """
        # Rack assignment for each GPU
        # GPU 0-99 -> rack 0, GPU 100-199 -> rack 1, etc.
        self.rack_indices = np.arange(self.n_gpus) // self.gpus_per_rack
        self.rack_indices = np.clip(self.rack_indices, 0, self.n_racks - 1)

        # Node assignment within rack
        gpu_in_rack = np.arange(self.n_gpus) % self.gpus_per_rack
        self.node_indices = gpu_in_rack // self.gpus_per_node

        # GPU position within node
        self.gpu_in_node = gpu_in_rack % self.gpus_per_node

        logger.debug(f"Assigned {self.n_gpus} GPUs to {self.n_racks} racks")

    def _init_latent_params(self) -> None:
        """
        Sample latent parameters from configured distributions.

        These parameters are fixed for the simulation lifetime and create
        diversity in GPU behavior - some GPUs will naturally be healthier,
        cooler, or more error-prone than others.
        """
        logger.info("Sampling latent parameters from distributions...")

        # Health score: Beta distribution (most GPUs healthy, some degraded)
        self.health_score = self._sample_distribution(
            self.latent_config.health_score,
            name="health_score",
            default_min=0.0,
            default_max=1.0,
        )

        # Aging rate: Uniform (all GPUs age at different rates)
        self.aging_rate = self._sample_distribution(
            self.latent_config.aging_rate,
            name="aging_rate",
            default_min=0.0,
            default_max=0.0001,
        )

        # Thermal resistance: Normal (manufacturing variance)
        self.thermal_resistance = self._sample_distribution(
            self.latent_config.thermal_resistance,
            name="thermal_resistance",
            default_min=0.7,
            default_max=1.3,
        )

        # Error susceptibility: Lognormal (right-skewed, some outliers)
        self.error_susceptibility = self._sample_distribution(
            self.latent_config.error_susceptibility,
            name="error_susceptibility",
            default_min=0.1,
            default_max=5.0,
        )

    def _sample_distribution(
        self,
        config: DistributionConfig,
        name: str,
        default_min: float,
        default_max: float,
    ) -> np.ndarray:
        """
        Sample n_gpus values from a configured distribution.

        Args:
            config: Distribution configuration
            name: Parameter name (for logging)
            default_min: Default minimum value for clamping
            default_max: Default maximum value for clamping

        Returns:
            NumPy array of shape (n_gpus,)
        """
        dist_type = config.distribution

        if dist_type == "uniform":
            min_val = config.min if config.min is not None else default_min
            max_val = config.max if config.max is not None else default_max
            samples = self._rng.uniform(min_val, max_val, self.n_gpus)

        elif dist_type == "normal":
            mean = config.mean if config.mean is not None else (default_min + default_max) / 2
            std = config.std if config.std is not None else (default_max - default_min) / 4
            samples = self._rng.normal(mean, std, self.n_gpus)
            # Clamp to valid range
            min_val = config.min if config.min is not None else default_min
            max_val = config.max if config.max is not None else default_max
            samples = np.clip(samples, min_val, max_val)

        elif dist_type == "beta":
            alpha = config.alpha if config.alpha is not None else 2.0
            beta = config.beta if config.beta is not None else 2.0
            samples = self._rng.beta(alpha, beta, self.n_gpus)
            # Scale to range if needed (beta is naturally 0-1)
            samples = samples * (default_max - default_min) + default_min

        elif dist_type == "lognormal":
            mean = config.mean if config.mean is not None else 0.0
            sigma = config.sigma if config.sigma is not None else 0.5
            samples = self._rng.lognormal(mean, sigma, self.n_gpus)
            # Clamp outliers
            min_val = config.min if config.min is not None else default_min
            max_val = config.max if config.max is not None else default_max
            samples = np.clip(samples, min_val, max_val)

        else:
            logger.warning(f"Unknown distribution '{dist_type}' for {name}, using uniform")
            samples = self._rng.uniform(default_min, default_max, self.n_gpus)

        logger.debug(
            f"Sampled {name}: mean={samples.mean():.4f}, "
            f"std={samples.std():.4f}, min={samples.min():.4f}, max={samples.max():.4f}"
        )
        return samples

    def _init_state(self) -> None:
        """
        Initialize mutable GPU state to baseline values.

        This creates the GPUState dataclass with initial values.
        State will be updated each simulation tick.
        """
        # Temperature: Start at idle temperature
        base_temp = 35.0
        # Add small variation based on thermal resistance
        temp_variation = (1.0 - self.thermal_resistance) * 10.0
        initial_temps = base_temp + temp_variation + self._rng.normal(0, 1, self.n_gpus)

        # Utilization: Start idle
        initial_util = np.zeros(self.n_gpus)

        # Memory: Start with small baseline usage (OS, drivers)
        initial_memory = self._rng.uniform(0.5, 2.0, self.n_gpus)

        # Power: Idle power based on spec
        idle_power = 50.0  # Watts at idle
        initial_power = idle_power + self._rng.normal(0, 5, self.n_gpus)
        initial_power = np.clip(initial_power, 40, 80)

        self.state = GPUState(
            temperatures=initial_temps.astype(np.float32),
            utilizations=initial_util.astype(np.float32),
            memory_used=initial_memory.astype(np.float32),
            power_draw=initial_power.astype(np.float32),
            ecc_correctable=np.zeros(self.n_gpus, dtype=np.int32),
            ecc_uncorrectable=np.zeros(self.n_gpus, dtype=np.int32),
            is_throttled=np.zeros(self.n_gpus, dtype=bool),
            throttle_duration=np.zeros(self.n_gpus, dtype=np.float32),
            current_health=self.health_score.copy(),
        )

    def _log_health_summary(self) -> None:
        """Log a summary of fleet health distribution."""
        health = self.state.current_health
        degraded = np.sum(health < 0.8)
        critical = np.sum(health < 0.5)

        logger.info(
            f"Fleet health summary: "
            f"mean={health.mean():.3f}, "
            f"degraded (< 0.8)={degraded} ({100*degraded/self.n_gpus:.1f}%), "
            f"critical (< 0.5)={critical} ({100*critical/self.n_gpus:.1f}%)"
        )

    def get_gpu_id(self, index: int) -> str:
        """Get string GPU ID from index."""
        return f"gpu-{index:05d}"

    def get_rack_id(self, index: int) -> str:
        """Get string rack ID from GPU index."""
        rack = self.rack_indices[index]
        return f"rack-{rack:03d}"

    def get_node_id(self, index: int) -> str:
        """Get string node ID from GPU index."""
        rack = self.rack_indices[index]
        node = self.node_indices[index]
        return f"node-{rack:03d}-{node:03d}"

    def get_gpu_ids_batch(self, indices: np.ndarray) -> list[str]:
        """Get GPU IDs for a batch of indices."""
        return [self.get_gpu_id(i) for i in indices]

    @property
    def rng(self) -> Generator:
        """Access the random generator (for use by engine)."""
        return self._rng
