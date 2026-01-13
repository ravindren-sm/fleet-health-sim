# =============================================================================
# Fleet Health Simulator - CLI Interface
# =============================================================================
# This module provides the command-line interface using Click.
#
# USAGE:
#   python -m fleet_health_sim run --config config.yaml
#   python -m fleet_health_sim run --config config.yaml --fleet-size 5000
#   python -m fleet_health_sim run --config config.yaml --log-level DEBUG
#
# WHY Click?
# - Clean decorator syntax for defining commands
# - Automatic help text generation
# - Type conversion and validation
# - Easy to add subcommands later
# =============================================================================

from __future__ import annotations

import logging
import sys
import time
from typing import Optional

import click

from fleet_health_sim.config import load_config
from fleet_health_sim.logging_setup import (
    setup_logging,
    ThroughputLogger,
    get_debug_sampler,
)
from fleet_health_sim.simulator.fleet import Fleet
from fleet_health_sim.simulator.engine import SimulationEngine
from fleet_health_sim.agent.features import FeatureEngine
from fleet_health_sim.pipeline.sinks import create_sink

logger = logging.getLogger(__name__)


@click.group()
@click.version_option(package_name="fleet-health-sim")
def main() -> None:
    """
    Fleet Health Simulator - GPU fleet telemetry simulation.

    A tool for generating realistic GPU telemetry at scale for
    learning, testing, and ML model development.
    """
    pass


@main.command()
@click.option(
    "--config", "-c",
    type=click.Path(exists=True),
    help="Path to YAML configuration file"
)
@click.option(
    "--fleet-size", "-n",
    type=int,
    help="Override fleet.total_gpus"
)
@click.option(
    "--ticks", "-t",
    type=int,
    help="Override simulation.ticks (0 = infinite)"
)
@click.option(
    "--seed", "-s",
    type=int,
    help="Override simulation.seed"
)
@click.option(
    "--log-level", "-l",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    help="Override logging.level"
)
@click.option(
    "--sample-rate",
    type=float,
    help="Override logging.sample_rate for debug logging"
)
@click.option(
    "--output", "-o",
    type=str,
    help="Override output.jsonl.path"
)
@click.option(
    "--no-features",
    is_flag=True,
    default=False,
    help="Disable feature computation (raw telemetry only)"
)
@click.option(
    "--json-logs",
    is_flag=True,
    default=False,
    help="Use JSON log format instead of text"
)
def run(
    config: Optional[str],
    fleet_size: Optional[int],
    ticks: Optional[int],
    seed: Optional[int],
    log_level: Optional[str],
    sample_rate: Optional[float],
    output: Optional[str],
    no_features: bool,
    json_logs: bool,
) -> None:
    """
    Run the fleet health simulation.

    Generates GPU telemetry events and writes them to the configured sink.
    Use Ctrl+C to stop if running with --ticks 0 (infinite).

    Examples:

        # Run with default config
        python -m fleet_health_sim run --config config.yaml

        # Scale up to 5000 GPUs
        python -m fleet_health_sim run -c config.yaml -n 5000

        # Quick test with 100 GPUs, 10 ticks
        python -m fleet_health_sim run -c config.yaml -n 100 -t 10 -l DEBUG
    """
    # Load and validate configuration
    try:
        cfg = load_config(
            config_path=config,
            fleet_size=fleet_size,
            ticks=ticks,
            seed=seed,
            log_level=log_level,
            sample_rate=sample_rate,
            output_path=output,
        )
    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        click.echo("Hint: Copy config.yaml.example to config.yaml and customize", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Configuration error: {e}", err=True)
        sys.exit(1)

    # Setup logging
    log_format = "json" if json_logs else cfg.logging.format
    setup_logging(
        level=cfg.logging.level,
        format=log_format,
        log_file=cfg.logging.file,
    )

    # Feature computation flag
    features_enabled = cfg.features.enabled and not no_features

    logger.info("=" * 70)
    logger.info("FLEET HEALTH SIMULATOR")
    logger.info("=" * 70)
    logger.info(f"Fleet size: {cfg.fleet.total_gpus} GPUs")
    logger.info(f"Racks: {cfg.fleet.racks}")
    logger.info(f"Tick interval: {cfg.simulation.tick_interval_ms}ms")
    logger.info(f"Total ticks: {cfg.simulation.ticks or 'infinite'}")
    logger.info(f"Seed: {cfg.simulation.seed}")
    logger.info(f"Features: {'enabled' if features_enabled else 'disabled'}")
    logger.info(f"Output: {cfg.output.sink_type} -> {cfg.output.jsonl.path}")
    logger.info("=" * 70)

    try:
        _run_simulation(cfg, features_enabled)
    except KeyboardInterrupt:
        logger.info("Simulation interrupted by user (Ctrl+C)")
    except Exception as e:
        logger.exception(f"Simulation failed: {e}")
        sys.exit(1)


def _run_simulation(cfg, features_enabled: bool) -> None:
    """
    Internal function to run the simulation loop.

    This is separated from the CLI command for cleaner error handling.
    """
    start_time = time.time()

    # Initialize fleet
    logger.info("Initializing GPU fleet...")
    fleet = Fleet(
        config=cfg.fleet,
        latent_config=cfg.latent_params,
        seed=cfg.simulation.seed,
    )

    # Initialize simulation engine
    logger.info("Initializing simulation engine...")
    engine = SimulationEngine(cfg, fleet)

    # Initialize feature engine (if enabled)
    feature_engine: Optional[FeatureEngine] = None
    if features_enabled:
        logger.info("Initializing feature engine...")
        feature_engine = FeatureEngine(
            n_gpus=cfg.fleet.total_gpus,
            config=cfg.features,
            tick_interval_ms=cfg.simulation.tick_interval_ms,
        )
        memory_mb = feature_engine.get_memory_usage_bytes() / (1024 * 1024)
        logger.info(f"Feature engine memory: {memory_mb:.1f} MB")

    # Initialize output sink
    logger.info("Initializing output sink...")
    sink = create_sink(cfg.output)

    # Initialize throughput logger
    throughput = ThroughputLogger(interval_ticks=cfg.logging.throughput_interval)

    # Get debug sample set (for selective logging in debug mode)
    debug_gpus = get_debug_sampler(
        sample_rate=cfg.logging.sample_rate,
        total_gpus=cfg.fleet.total_gpus,
        racks=cfg.fleet.racks,
    )

    logger.info(f"Debug sampling: {len(debug_gpus)} GPUs ({100*len(debug_gpus)/cfg.fleet.total_gpus:.1f}%)")
    logger.info("-" * 70)
    logger.info("Starting simulation loop...")

    total_events = 0
    total_bytes = 0

    try:
        for events in engine.run():
            tick = engine.current_tick

            # Apply feature engineering (if enabled)
            if feature_engine is not None:
                enriched_events = feature_engine.process(events)
            else:
                # Create enriched events without features (for type compatibility)
                # In this case, we just write raw events
                enriched_events = events  # type: ignore

            # Write to sink
            bytes_written = sink.write(enriched_events)  # type: ignore

            total_events += len(events)
            total_bytes += bytes_written

            # Record throughput metrics
            throughput.record(tick, len(events), bytes_written)
            throughput.maybe_log(tick)

            # Debug logging for sampled GPUs
            if logger.isEnabledFor(logging.DEBUG) and tick % 10 == 0:
                _log_sample_events(events, debug_gpus, tick)

    finally:
        # Clean up
        sink.flush()
        sink.close()

    # Final summary
    elapsed = time.time() - start_time
    events_per_sec = total_events / elapsed if elapsed > 0 else 0
    mb_written = total_bytes / (1024 * 1024)

    logger.info("-" * 70)
    logger.info("SIMULATION COMPLETE")
    logger.info("-" * 70)
    logger.info(f"Duration: {elapsed:.1f} seconds")
    logger.info(f"Ticks: {engine.current_tick}")
    logger.info(f"Total events: {total_events:,}")
    logger.info(f"Total output: {mb_written:.1f} MB")
    logger.info(f"Throughput: {events_per_sec:,.0f} events/sec")
    logger.info("=" * 70)


def _log_sample_events(events, sample_indices: set[int], tick: int) -> None:
    """Log a sample of events for debugging."""
    for i, event in enumerate(events):
        if i in sample_indices:
            logger.debug(
                f"[Tick {tick}] {event.gpu_id}: "
                f"temp={event.metrics.temperature_c:.1f}°C, "
                f"util={event.metrics.utilization_pct:.1f}%, "
                f"power={event.metrics.power_watts:.0f}W, "
                f"throttled={event.throttle.is_throttled}"
            )
            # Only log first sample to avoid spam
            break


@main.command()
@click.option(
    "--config", "-c",
    type=click.Path(exists=True),
    required=True,
    help="Path to YAML configuration file"
)
def validate(config: str) -> None:
    """
    Validate a configuration file without running simulation.

    Checks that:
    - File exists and is valid YAML
    - All required fields are present
    - Values are within valid ranges

    Example:
        python -m fleet_health_sim validate --config config.yaml
    """
    try:
        cfg = load_config(config_path=config)
        click.echo("Configuration is valid!")
        click.echo(f"  Fleet size: {cfg.fleet.total_gpus}")
        click.echo(f"  Racks: {cfg.fleet.racks}")
        click.echo(f"  Tick interval: {cfg.simulation.tick_interval_ms}ms")
        click.echo(f"  Ticks: {cfg.simulation.ticks or 'infinite'}")
        click.echo(f"  Output: {cfg.output.sink_type}")
    except Exception as e:
        click.echo(f"Configuration error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
