# =============================================================================
# Fleet Health Simulator - Configuration
# =============================================================================
# This module handles loading and validating configuration from YAML files
# and CLI arguments.
#
# DESIGN PHILOSOPHY:
# - Pydantic models for validation with clear error messages
# - Nested structure mirrors the config.yaml file
# - CLI arguments can override config file values
# - All defaults are defined in the models, not scattered in code
#
# WHY Pydantic for config?
# - Type-safe: catch typos and invalid values early
# - Self-documenting: Field descriptions serve as documentation
# - Composable: CLI overrides merge cleanly with file config
# =============================================================================

from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

logger = logging.getLogger(__name__)


# =============================================================================
# Fleet Configuration
# =============================================================================

class FleetConfig(BaseModel):
    """Configuration for the simulated GPU fleet structure."""

    total_gpus: int = Field(
        default=1000,
        ge=1,
        le=100000,
        description="Total number of GPUs to simulate"
    )

    racks: int = Field(
        default=10,
        ge=1,
        le=1000,
        description="Number of racks in the fleet"
    )

    gpus_per_node: int = Field(
        default=8,
        ge=1,
        le=16,
        description="GPUs per compute node"
    )

    gpu_model: str = Field(
        default="NVIDIA A100",
        description="GPU model name (for metadata)"
    )

    @model_validator(mode="after")
    def validate_fleet_structure(self) -> "FleetConfig":
        """Ensure fleet structure is valid."""
        gpus_per_rack = self.total_gpus / self.racks
        if gpus_per_rack < self.gpus_per_node:
            logger.warning(
                f"Fleet config: {gpus_per_rack:.1f} GPUs per rack is less than "
                f"{self.gpus_per_node} GPUs per node. Some racks will be underfilled."
            )
        return self


# =============================================================================
# Simulation Configuration
# =============================================================================

class SimulationConfig(BaseModel):
    """Configuration for simulation timing and randomness."""

    tick_interval_ms: int = Field(
        default=1000,
        ge=10,
        le=60000,
        description="Time between ticks in milliseconds"
    )

    ticks: int = Field(
        default=100,
        ge=0,  # 0 = infinite
        description="Total ticks to simulate (0 = infinite)"
    )

    seed: int = Field(
        default=42,
        ge=0,
        description="Random seed for reproducibility"
    )

    base_temperature_c: float = Field(
        default=35.0,
        ge=15.0,
        le=50.0,
        description="Base GPU temperature when idle (°C)"
    )

    throttle_temperature_c: float = Field(
        default=83.0,
        ge=70.0,
        le=100.0,
        description="Temperature threshold for throttling (°C)"
    )

    realtime: bool = Field(
        default=True,
        description="Run in real-time (vs. as fast as possible)"
    )


# =============================================================================
# Latent Parameter Configuration
# =============================================================================

class DistributionConfig(BaseModel):
    """Configuration for a probability distribution used in latent params."""

    distribution: Literal["uniform", "normal", "beta", "lognormal"] = Field(
        default="uniform",
        description="Distribution type"
    )

    # Uniform distribution parameters
    min: Optional[float] = Field(default=None, description="Minimum value (uniform)")
    max: Optional[float] = Field(default=None, description="Maximum value (uniform)")

    # Normal/lognormal distribution parameters
    mean: Optional[float] = Field(default=None, description="Mean (normal/lognormal)")
    std: Optional[float] = Field(default=None, description="Std dev (normal)")
    sigma: Optional[float] = Field(default=None, description="Sigma (lognormal)")

    # Beta distribution parameters
    alpha: Optional[float] = Field(default=None, description="Alpha (beta)")
    beta: Optional[float] = Field(default=None, description="Beta (beta)")


class LatentParamsConfig(BaseModel):
    """Configuration for latent GPU parameters that affect behavior."""

    health_score: DistributionConfig = Field(
        default_factory=lambda: DistributionConfig(
            distribution="beta", alpha=8.0, beta=2.0
        )
    )

    aging_rate: DistributionConfig = Field(
        default_factory=lambda: DistributionConfig(
            distribution="uniform", min=0.0, max=0.0001
        )
    )

    thermal_resistance: DistributionConfig = Field(
        default_factory=lambda: DistributionConfig(
            distribution="normal", mean=1.0, std=0.1, min=0.7, max=1.3
        )
    )

    error_susceptibility: DistributionConfig = Field(
        default_factory=lambda: DistributionConfig(
            distribution="lognormal", mean=0.0, sigma=0.3
        )
    )


# =============================================================================
# Feature Engineering Configuration
# =============================================================================

class EMAConfig(BaseModel):
    """Configuration for Exponential Moving Average calculations."""

    alpha_5m: float = Field(
        default=0.0066,
        ge=0.0,
        le=1.0,
        description="EMA alpha for 5-minute window"
    )


class WindowConfig(BaseModel):
    """Configuration for rolling window sizes."""

    ecc_window: int = Field(
        default=3600,
        ge=1,
        description="Window size for ECC rate calculation (ticks)"
    )

    throttle_window: int = Field(
        default=3600,
        ge=1,
        description="Window size for throttle duty cycle (ticks)"
    )


class FeaturesConfig(BaseModel):
    """Configuration for feature engineering."""

    enabled: bool = Field(
        default=True,
        description="Enable feature computation"
    )

    ema: EMAConfig = Field(default_factory=EMAConfig)
    windows: WindowConfig = Field(default_factory=WindowConfig)


# =============================================================================
# Output Configuration
# =============================================================================

class JSONLConfig(BaseModel):
    """Configuration for JSONL file output."""

    path: str = Field(
        default="./output/telemetry",
        description="Base path for output files"
    )

    rotate_size_mb: int = Field(
        default=100,
        ge=1,
        le=10000,
        description="Rotate files at this size (MB)"
    )

    rotate_interval_sec: int = Field(
        default=0,
        ge=0,
        description="Rotate files after this duration (0 = disabled)"
    )

    compress: bool = Field(
        default=False,
        description="Compress rotated files with gzip"
    )


class KafkaConfig(BaseModel):
    """Configuration for Kafka output (placeholder)."""

    bootstrap_servers: str = Field(
        default="localhost:9092",
        description="Kafka bootstrap servers"
    )

    topic: str = Field(
        default="gpu-telemetry",
        description="Kafka topic name"
    )

    compression: str = Field(
        default="snappy",
        description="Compression codec"
    )

    batch_size: int = Field(
        default=1000,
        ge=1,
        description="Batch size for producer"
    )

    linger_ms: int = Field(
        default=100,
        ge=0,
        description="Linger time in milliseconds"
    )


class OutputConfig(BaseModel):
    """Configuration for telemetry output."""

    sink_type: Literal["jsonl", "kafka"] = Field(
        default="jsonl",
        description="Output sink type"
    )

    jsonl: JSONLConfig = Field(default_factory=JSONLConfig)
    kafka: KafkaConfig = Field(default_factory=KafkaConfig)


# =============================================================================
# Logging Configuration
# =============================================================================

class LoggingConfig(BaseModel):
    """Configuration for logging behavior."""

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="Log level"
    )

    format: Literal["text", "json"] = Field(
        default="text",
        description="Log output format"
    )

    file: Optional[str] = Field(
        default=None,
        description="Log file path (None = console only)"
    )

    sample_rate: float = Field(
        default=0.01,
        ge=0.0,
        le=1.0,
        description="Sample rate for debug GPU logging"
    )

    throughput_interval: int = Field(
        default=10,
        ge=0,
        description="Ticks between throughput logs (0 = disabled)"
    )


# =============================================================================
# Failure Injection Configuration (Placeholders)
# =============================================================================

class FailureModeConfig(BaseModel):
    """Configuration for a single failure injection mode."""

    enabled: bool = Field(default=False)
    probability_per_tick: float = Field(default=0.0, ge=0.0, le=1.0)


class ThermalSpikeConfig(FailureModeConfig):
    """Configuration for thermal spike injection."""
    pass


class MemoryLeakConfig(FailureModeConfig):
    """Configuration for memory leak injection."""
    leak_rate_gb_per_tick: float = Field(default=0.1, ge=0.0)


class HardFailureConfig(FailureModeConfig):
    """Configuration for hard failure injection."""
    pass


class CascadeConfig(FailureModeConfig):
    """Configuration for cascading failure injection."""
    spread_probability: float = Field(default=0.3, ge=0.0, le=1.0)


class FailureInjectionConfig(BaseModel):
    """Configuration for failure injection."""

    enabled: bool = Field(default=False)
    thermal_spike: ThermalSpikeConfig = Field(default_factory=ThermalSpikeConfig)
    memory_leak: MemoryLeakConfig = Field(default_factory=MemoryLeakConfig)
    hard_failure: HardFailureConfig = Field(default_factory=HardFailureConfig)
    cascade: CascadeConfig = Field(default_factory=CascadeConfig)


# =============================================================================
# Root Configuration
# =============================================================================

class SimulatorConfig(BaseModel):
    """
    Root configuration for the Fleet Health Simulator.

    This is the top-level configuration model that contains all sub-configurations.
    It can be loaded from a YAML file and overridden with CLI arguments.
    """

    fleet: FleetConfig = Field(default_factory=FleetConfig)
    simulation: SimulationConfig = Field(default_factory=SimulationConfig)
    latent_params: LatentParamsConfig = Field(default_factory=LatentParamsConfig)
    features: FeaturesConfig = Field(default_factory=FeaturesConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    failure_injection: FailureInjectionConfig = Field(default_factory=FailureInjectionConfig)

    @classmethod
    def from_yaml(cls, path: str | Path) -> "SimulatorConfig":
        """
        Load configuration from a YAML file.

        Args:
            path: Path to the YAML configuration file

        Returns:
            SimulatorConfig instance

        Raises:
            FileNotFoundError: If config file doesn't exist
            ValidationError: If config values are invalid
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Configuration file not found: {path}")

        logger.info(f"Loading configuration from {path}")

        with open(path, "r") as f:
            data = yaml.safe_load(f)

        if data is None:
            logger.warning(f"Config file {path} is empty, using defaults")
            data = {}

        return cls.model_validate(data)


def load_config(
    config_path: Optional[str] = None,
    *,
    fleet_size: Optional[int] = None,
    ticks: Optional[int] = None,
    seed: Optional[int] = None,
    log_level: Optional[str] = None,
    sample_rate: Optional[float] = None,
    output_path: Optional[str] = None,
) -> SimulatorConfig:
    """
    Load configuration with optional CLI overrides.

    This is the main entry point for loading configuration. It:
    1. Loads base config from YAML file (if provided)
    2. Applies CLI argument overrides
    3. Validates the final configuration

    Args:
        config_path: Path to YAML config file (None = use defaults)
        fleet_size: Override fleet.total_gpus
        ticks: Override simulation.ticks
        seed: Override simulation.seed
        log_level: Override logging.level
        sample_rate: Override logging.sample_rate
        output_path: Override output.jsonl.path

    Returns:
        Validated SimulatorConfig instance
    """
    # Start with file config or defaults
    if config_path:
        config = SimulatorConfig.from_yaml(config_path)
    else:
        logger.info("No config file provided, using defaults")
        config = SimulatorConfig()

    # Apply CLI overrides
    # We create a dict of overrides and use model_copy for immutability
    if fleet_size is not None:
        logger.info(f"CLI override: fleet.total_gpus = {fleet_size}")
        config.fleet.total_gpus = fleet_size

    if ticks is not None:
        logger.info(f"CLI override: simulation.ticks = {ticks}")
        config.simulation.ticks = ticks

    if seed is not None:
        logger.info(f"CLI override: simulation.seed = {seed}")
        config.simulation.seed = seed

    if log_level is not None:
        log_level_upper = log_level.upper()
        if log_level_upper in ("DEBUG", "INFO", "WARNING", "ERROR"):
            logger.info(f"CLI override: logging.level = {log_level_upper}")
            config.logging.level = log_level_upper  # type: ignore
        else:
            logger.warning(f"Invalid log level '{log_level}', ignoring")

    if sample_rate is not None:
        logger.info(f"CLI override: logging.sample_rate = {sample_rate}")
        config.logging.sample_rate = sample_rate

    if output_path is not None:
        logger.info(f"CLI override: output.jsonl.path = {output_path}")
        config.output.jsonl.path = output_path

    return config
