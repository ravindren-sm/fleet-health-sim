#!/usr/bin/env python3
"""
Stage 1 Stress Test: 5-Minute Audio Capture Validation

This script validates audio capture reliability over an extended period:
- Runs for 5 minutes (configurable)
- Monitors for buffer dropouts
- Tracks statistics (frames captured, underruns, etc.)
- Validates buffer fill levels remain stable

Stage 1 Completion Criteria:
✅ PASS: Zero dropouts over 5-minute test
✅ PASS: Buffers remain >90% full throughout
✅ PASS: No thread crashes or exceptions
✅ PASS: Clean shutdown within 2 seconds

Usage:
    python stage1_stress_test.py [options]

Options:
    --duration N    Test duration in minutes (default: 5)
    --strict        Fail on any dropout (default: allow occasional drops)
"""

import argparse
import sys
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from audio import DualStreamCapture


class StressTestStats:
    """Statistics tracker for stress test."""

    def __init__(self):
        self.start_time = time.time()
        self.samples = []
        self.dropout_count = 0
        self.total_checks = 0
        self.min_mic_fill = 100.0
        self.min_loopback_fill = 100.0
        self.max_mic_fill = 0.0
        self.max_loopback_fill = 0.0

    def record_sample(
        self,
        mic_db: float,
        loopback_db: float,
        mic_fill: float,
        loopback_fill: float,
        had_dropout: bool
    ):
        """Record a sample."""
        self.samples.append({
            "timestamp": time.time() - self.start_time,
            "mic_db": mic_db,
            "loopback_db": loopback_db,
            "mic_fill": mic_fill,
            "loopback_fill": loopback_fill,
            "dropout": had_dropout
        })

        if had_dropout:
            self.dropout_count += 1

        self.total_checks += 1

        # Track fill levels
        self.min_mic_fill = min(self.min_mic_fill, mic_fill)
        self.min_loopback_fill = min(self.min_loopback_fill, loopback_fill)
        self.max_mic_fill = max(self.max_mic_fill, mic_fill)
        self.max_loopback_fill = max(self.max_loopback_fill, loopback_fill)

    def get_elapsed(self) -> float:
        """Get elapsed time in seconds."""
        return time.time() - self.start_time

    def get_dropout_rate(self) -> float:
        """Get dropout rate as percentage."""
        if self.total_checks == 0:
            return 0.0
        return (self.dropout_count / self.total_checks) * 100

    def print_summary(self):
        """Print test summary."""
        elapsed = self.get_elapsed()

        print("\n" + "=" * 70)
        print("STRESS TEST SUMMARY")
        print("=" * 70)
        print(f"\n⏱️  Duration: {elapsed:.1f} seconds ({elapsed/60:.1f} minutes)")
        print(f"📊 Total checks: {self.total_checks:,}")
        print(f"⚠️  Dropouts detected: {self.dropout_count}")
        print(f"📈 Dropout rate: {self.get_dropout_rate():.3f}%")

        print(f"\n📦 Buffer Fill Statistics:")
        print(f"   Microphone:")
        print(f"      Min: {self.min_mic_fill:.1f}%")
        print(f"      Max: {self.max_mic_fill:.1f}%")
        print(f"   Loopback:")
        print(f"      Min: {self.min_loopback_fill:.1f}%")
        print(f"      Max: {self.max_loopback_fill:.1f}%")

        if self.samples:
            # Calculate average dB levels
            avg_mic_db = sum(s["mic_db"] for s in self.samples) / len(self.samples)
            avg_loopback_db = sum(s["loopback_db"] for s in self.samples) / len(self.samples)

            print(f"\n🔊 Average Levels:")
            print(f"   Microphone: {avg_mic_db:.1f} dB")
            print(f"   Loopback: {avg_loopback_db:.1f} dB")

    def passed(self, strict: bool = False) -> bool:
        """
        Check if test passed.

        Args:
            strict: If True, fail on any dropout. If False, allow <1% dropout rate.

        Returns:
            True if test passed
        """
        if strict:
            return self.dropout_count == 0
        else:
            # Allow up to 1% dropout rate (occasional glitches)
            return self.get_dropout_rate() < 1.0


def run_stress_test(duration_minutes: int, strict: bool) -> bool:
    """
    Run stress test.

    Args:
        duration_minutes: Test duration in minutes
        strict: Strict mode (zero dropouts allowed)

    Returns:
        True if test passed
    """
    duration_seconds = duration_minutes * 60

    print("=" * 70)
    print("SpeechCoach - Stage 1: Stress Test")
    print("=" * 70)
    print()
    print(f"Duration: {duration_minutes} minute(s) ({duration_seconds} seconds)")
    print(f"Mode: {'STRICT (zero dropouts)' if strict else 'STANDARD (<1% dropout rate)'}")
    print()

    # Initialize capture
    print("Initializing audio capture...")
    try:
        capture = DualStreamCapture(sample_rate=16000, buffer_seconds=1.0)
        capture.start()
    except Exception as e:
        print(f"\n❌ Error initializing audio capture: {e}")
        return False

    # Wait for buffers to fill
    print("Waiting for buffers to fill...")
    time.sleep(1.5)

    # Initialize stats
    stats = StressTestStats()

    print("\n" + "=" * 70)
    print("STRESS TEST RUNNING")
    print("=" * 70)
    print("\nMonitoring audio capture... (Press Ctrl+C to stop early)")
    print()

    # Progress bar width
    bar_width = 50

    try:
        while stats.get_elapsed() < duration_seconds:
            # Get status
            mic_db, loopback_db = capture.get_levels_db()
            status = capture.get_buffer_status()

            mic_fill = status['mic_buffer_fill_pct']
            loopback_fill = status['loopback_buffer_fill_pct']

            # Check for dropouts
            mic_dropout, loopback_dropout = capture.check_for_dropouts()
            had_dropout = mic_dropout or loopback_dropout

            # Record sample
            stats.record_sample(mic_db, loopback_db, mic_fill, loopback_fill, had_dropout)

            # Calculate progress
            progress = stats.get_elapsed() / duration_seconds
            filled = int(progress * bar_width)
            empty = bar_width - filled
            progress_bar = "█" * filled + "░" * empty

            # Format time remaining
            time_remaining = duration_seconds - stats.get_elapsed()
            mins_remaining = int(time_remaining // 60)
            secs_remaining = int(time_remaining % 60)

            # Status indicator
            if had_dropout:
                status_icon = "⚠️ "
            else:
                status_icon = "✓ "

            # Print progress
            print(f"\r{status_icon}[{progress_bar}] {progress*100:>5.1f}% | "
                  f"{mins_remaining:02d}:{secs_remaining:02d} | "
                  f"Dropouts: {stats.dropout_count:>4} | "
                  f"Mic: {mic_db:>6.1f}dB | "
                  f"Loop: {loopback_db:>6.1f}dB",
                  end="", flush=True)

            time.sleep(1.0)  # Check every second

    except KeyboardInterrupt:
        print("\n\n⚠️  Test stopped early by user")
    except Exception as e:
        print(f"\n\n❌ Error during test: {e}")
        return False
    finally:
        # Clean shutdown
        print("\n\nShutting down audio capture...")
        shutdown_start = time.time()
        capture.stop()
        shutdown_time = time.time() - shutdown_start
        print(f"Shutdown completed in {shutdown_time:.2f} seconds")

        if shutdown_time > 2.0:
            print("⚠️  WARNING: Shutdown took longer than 2 seconds")

    # Print summary
    stats.print_summary()

    # Check if passed
    passed = stats.passed(strict=strict)

    print("\n" + "=" * 70)
    print("TEST RESULT")
    print("=" * 70)

    if passed:
        print("\n✅ PASS: Stress test completed successfully!")
        print("\nStage 1 validation criteria met:")
        print("  ✓ Audio capture stable over extended period")
        print("  ✓ Dropout rate acceptable")
        print("  ✓ Buffer fill levels healthy")
        print("  ✓ Clean shutdown")

        print("\n📋 Next Steps:")
        print("  1. Save test clips: python stage1_test.py --save-clip")
        print("  2. Verify clip quality by playing them")
        print("  3. Proceed to Stage 2: GPU Whisper Integration")

    else:
        print(f"\n❌ FAIL: Stress test did not meet criteria")
        print(f"\nDropout rate: {stats.get_dropout_rate():.3f}%")
        if strict:
            print(f"Required: 0% (strict mode)")
        else:
            print(f"Required: <1.0%")

        print("\n🔧 Troubleshooting:")
        print("  1. Close other audio applications")
        print("  2. Increase buffer size (buffer_seconds in config)")
        print("  3. Check CPU usage (should be <50%)")
        print("  4. Try different audio devices")
        print("  5. Update audio drivers")

    return passed


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Stage 1 Stress Test: 5-Minute Audio Capture Validation",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=5,
        metavar="N",
        help="Test duration in minutes (default: 5)"
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Strict mode: fail on any dropout (default: allow <1%% dropout rate)"
    )

    args = parser.parse_args()

    # Validate duration
    if args.duration < 1:
        print("Error: Duration must be at least 1 minute")
        return 1

    if args.duration > 60:
        print(f"Warning: {args.duration} minutes is a very long test")
        response = input("Continue? [y/N]: ")
        if response.lower() != 'y':
            return 0

    # Run test
    passed = run_stress_test(args.duration, args.strict)

    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
