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


# =============================================================================
# Game Commands - Learning Mode
# =============================================================================

@main.group()
def game() -> None:
    """
    Learning game with levels and challenges.

    Progress through 7 levels to master GPU fleet monitoring.
    See GAME.md for full documentation.

    Commands:
        status    - Show your current progress
        challenge - Show current challenge details
        verify    - Verify challenge completion
        hint      - Get a hint for current challenge
        reset     - Reset progress to beginning
    """
    pass


@game.command()
def status() -> None:
    """Show your current game progress."""
    from fleet_health_sim.game import load_progress, LEVELS, get_current_challenge

    progress = load_progress()
    challenge = get_current_challenge(progress)

    # Header
    click.echo()
    click.echo("=" * 60)
    click.echo("       FLEET HEALTH SIMULATOR - LEARNING GAME")
    click.echo("=" * 60)
    click.echo()

    # Progress bar
    pct = progress.get_progress_pct()
    bar_width = 40
    filled = int(bar_width * pct / 100)
    bar = "█" * filled + "░" * (bar_width - filled)
    click.echo(f"  Overall Progress: [{bar}] {pct:.0f}%")
    click.echo()

    # Level overview
    click.echo("  LEVELS:")
    for level in LEVELS:
        completed, total = progress.get_level_progress(level.number)
        if level.number < progress.current_level:
            status = click.style("✓ COMPLETE", fg="green")
        elif level.number == progress.current_level:
            status = click.style(f"► IN PROGRESS ({completed}/{total})", fg="yellow")
        else:
            status = click.style("○ LOCKED", fg="bright_black")

        click.echo(f"    {level.emoji} Level {level.number}: {level.name:15} {status}")

    click.echo()

    # Current challenge
    if challenge:
        click.echo(f"  CURRENT CHALLENGE: {challenge.id} - {challenge.name}")
        click.echo(f"  {challenge.description}")
    else:
        click.echo(click.style("  🏆 CONGRATULATIONS! You've completed all levels!", fg="green"))

    click.echo()

    # Achievements
    if progress.achievements:
        click.echo(f"  ACHIEVEMENTS ({len(progress.achievements)}):")
        for ach in progress.achievements[-5:]:  # Show last 5
            click.echo(f"    🏆 {ach}")
        if len(progress.achievements) > 5:
            click.echo(f"    ... and {len(progress.achievements) - 5} more")
    else:
        click.echo("  ACHIEVEMENTS: None yet - complete challenges to earn them!")

    click.echo()
    click.echo("-" * 60)
    click.echo("  Commands: game challenge | game verify | game hint")
    click.echo("=" * 60)
    click.echo()


@game.command()
def challenge() -> None:
    """Show details of the current challenge."""
    from fleet_health_sim.game import load_progress, get_current_challenge, get_level

    progress = load_progress()
    challenge = get_current_challenge(progress)
    level = get_level(progress.current_level)

    if not challenge or not level:
        click.echo(click.style("🏆 You've completed all challenges!", fg="green"))
        return

    click.echo()
    click.echo("=" * 60)
    click.echo(f"  {level.emoji} LEVEL {level.number}: {level.name.upper()}")
    click.echo("=" * 60)
    click.echo()
    click.echo(f"  Challenge {challenge.id}: {challenge.name}")
    click.echo("-" * 60)
    click.echo()
    click.echo(click.style("  DESCRIPTION:", fg="cyan"))
    click.echo(f"  {challenge.description}")
    click.echo()
    click.echo(click.style("  WHAT YOU'LL LEARN:", fg="cyan"))
    click.echo(f"  {challenge.learning}")
    click.echo()
    click.echo(click.style("  TASK:", fg="cyan"))
    for line in challenge.task.strip().split("\n"):
        click.echo(f"  {line}")
    click.echo()
    click.echo("-" * 60)
    click.echo("  When ready, run: python -m fleet_health_sim game verify")
    click.echo("  Need help? Run: python -m fleet_health_sim game hint")
    click.echo("=" * 60)
    click.echo()


@game.command()
@click.option("--answer", "-a", type=str, help="Answer for quiz/manual verification")
def verify(answer: Optional[str]) -> None:
    """Verify completion of the current challenge."""
    from fleet_health_sim.game import (
        load_progress, save_progress, get_current_challenge,
        verify_challenge, get_verification_prompt
    )

    progress = load_progress()
    challenge = get_current_challenge(progress)

    if not challenge:
        click.echo(click.style("🏆 No more challenges! You've completed the game!", fg="green"))
        return

    click.echo()
    click.echo(f"Verifying challenge {challenge.id}: {challenge.name}...")
    click.echo()

    # If no answer provided, show prompt
    if answer is None and challenge.verify_type in ("quiz", "manual"):
        prompt = get_verification_prompt(challenge)
        click.echo(prompt)
        answer = click.prompt("Your answer")

    # Run verification
    result = verify_challenge(challenge, answer)

    if result.passed:
        click.echo(click.style(str(result), fg="green"))

        # Update progress
        new_achievements = progress.complete_challenge(
            progress.current_level,
            progress.current_challenge
        )

        # Show achievements
        for ach in new_achievements:
            click.echo()
            click.echo(click.style(f"  🏆 ACHIEVEMENT UNLOCKED: {ach}!", fg="yellow"))

        save_progress(progress)

        # Show next challenge
        next_challenge = get_current_challenge(progress)
        if next_challenge:
            click.echo()
            click.echo(f"Next up: {next_challenge.id} - {next_challenge.name}")
            click.echo("Run 'game challenge' to see details.")
        else:
            click.echo()
            click.echo(click.style("🏆 CONGRATULATIONS! You've completed all challenges!", fg="green"))
            click.echo(click.style("   You are now a FLEET MASTER!", fg="yellow"))
    else:
        click.echo(click.style(str(result), fg="red"))
        click.echo()
        click.echo("Need help? Run: python -m fleet_health_sim game hint")

    click.echo()


@game.command()
def hint() -> None:
    """Get a hint for the current challenge."""
    from fleet_health_sim.game import load_progress, save_progress, get_current_challenge

    progress = load_progress()
    challenge = get_current_challenge(progress)

    if not challenge:
        click.echo("No current challenge!")
        return

    progress.hints_used += 1
    save_progress(progress)

    click.echo()
    click.echo(f"💡 HINT for {challenge.id} - {challenge.name}:")
    click.echo("-" * 50)
    click.echo(f"  {challenge.hint}")
    click.echo("-" * 50)
    click.echo(f"  (Hints used: {progress.hints_used})")
    click.echo()


@game.command()
@click.confirmation_option(prompt="Are you sure you want to reset all progress?")
def reset() -> None:
    """Reset game progress to the beginning."""
    from fleet_health_sim.game.progress import reset_progress

    reset_progress()
    click.echo()
    click.echo(click.style("Progress reset!", fg="yellow"))
    click.echo("Run 'game status' to see your fresh start.")
    click.echo()


@game.command()
def leaderboard() -> None:
    """Show local completion stats."""
    from fleet_health_sim.game import load_progress
    from datetime import datetime

    progress = load_progress()

    click.echo()
    click.echo("=" * 50)
    click.echo("           LOCAL LEADERBOARD")
    click.echo("=" * 50)
    click.echo()

    # Calculate time
    started = datetime.fromisoformat(progress.started_at.replace("Z", "+00:00"))
    elapsed = datetime.now(started.tzinfo) - started

    click.echo(f"  Started: {started.strftime('%Y-%m-%d %H:%M')}")
    click.echo(f"  Elapsed: {elapsed.days}d {elapsed.seconds // 3600}h")
    click.echo(f"  Challenges: {len(progress.completed_challenges)}/28")
    click.echo(f"  Achievements: {len(progress.achievements)}")
    click.echo(f"  Hints used: {progress.hints_used}")
    click.echo()

    # Score (just for fun)
    score = (len(progress.completed_challenges) * 100) - (progress.hints_used * 10)
    click.echo(f"  SCORE: {max(0, score)} points")
    click.echo()
    click.echo("=" * 50)
    click.echo()


if __name__ == "__main__":
    main()
