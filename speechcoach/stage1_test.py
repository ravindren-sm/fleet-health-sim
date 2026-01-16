#!/usr/bin/env python3
"""
Stage 1 Test: Live Audio Level Display

This script validates audio capture functionality:
- Lists available audio devices
- Displays live dB levels for mic and loopback
- Saves test clips for quality verification
- Real-time buffer status monitoring

Usage:
    python stage1_test.py [options]

Options:
    --no-loopback    Disable loopback capture (mic only)
    --save-clip      Save a 10-second test clip after monitoring
    --duration N     Monitor for N seconds (default: continuous)

Controls:
    Ctrl+C          Stop monitoring and exit
    S (during run)  Save 10-second test clip

Stage 1 Completion Criteria:
- Device enumeration works
- Live dB levels update smoothly at 10 Hz
- Test clips save and playback cleanly
- No audio dropouts during capture
"""

import argparse
import sys
import time
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from audio import DualStreamCapture, list_audio_devices


def create_level_bar(db_value: float, width: int = 40) -> str:
    """
    Create ASCII level meter bar.

    Args:
        db_value: dB value (-100 to 0)
        width: Width of bar in characters

    Returns:
        ASCII bar string
    """
    # Map dB to bar width (-60 dB = 0, 0 dB = full width)
    db_min = -60
    db_max = 0

    # Clamp and normalize
    db_clamped = max(db_min, min(db_max, db_value))
    normalized = (db_clamped - db_min) / (db_max - db_min)

    filled = int(normalized * width)
    empty = width - filled

    # Color coding based on level
    if db_value > -6:
        bar_char = "█"  # Red zone (clipping danger)
        color = "\033[91m"  # Red
    elif db_value > -12:
        bar_char = "▓"  # Yellow zone (good level)
        color = "\033[93m"  # Yellow
    else:
        bar_char = "▒"  # Green zone (safe)
        color = "\033[92m"  # Green

    reset = "\033[0m"

    return f"{color}{bar_char * filled}{reset}{'░' * empty}"


def display_device_info():
    """Display available audio devices."""
    print("=" * 70)
    print("SpeechCoach - Stage 1: Audio Capture Validation")
    print("=" * 70)
    print()

    print("Enumerating audio devices...")
    mics, loopbacks = list_audio_devices()

    print(f"\n📱 MICROPHONES ({len(mics)} found):")
    if mics:
        for i, mic in enumerate(mics):
            is_default = "✓ DEFAULT" if i == 0 else ""
            print(f"  [{i}] {mic.name} {is_default}")
            print(f"      Channels: {mic.channels}")
    else:
        print("  ❌ No microphones found!")
        return False

    print(f"\n🔊 LOOPBACK DEVICES ({len(loopbacks)} found):")
    if loopbacks:
        for i, loopback in enumerate(loopbacks):
            is_default = "✓ DEFAULT" if i == 0 else ""
            print(f"  [{i}] {loopback.name} {is_default}")
            print(f"      Channels: {loopback.channels}")
    else:
        print("  ⚠️  No loopback devices found!")
        print("      Install VB-CABLE or enable 'Stereo Mix' in Windows Sound settings")

    print()
    return True


def live_monitoring(capture: DualStreamCapture, duration: int = None):
    """
    Live audio level monitoring.

    Args:
        capture: DualStreamCapture instance
        duration: Optional duration in seconds (None = infinite)
    """
    print("\n" + "=" * 70)
    print("LIVE AUDIO MONITORING")
    print("=" * 70)
    print()
    print("Reading audio levels... (Press Ctrl+C to stop)")
    print()
    print("Legend:")
    print("  🟢 Green (-60 to -12 dB): Safe level")
    print("  🟡 Yellow (-12 to -6 dB): Good speech level")
    print("  🔴 Red (-6 to 0 dB): Clipping danger!")
    print()

    start_time = time.time()
    frame_count = 0
    dropout_warnings = 0

    try:
        while True:
            # Check duration
            if duration is not None:
                elapsed = time.time() - start_time
                if elapsed >= duration:
                    print("\n\nMonitoring duration complete!")
                    break

            # Get levels
            mic_db, loopback_db = capture.get_levels_db()
            status = capture.get_buffer_status()

            # Create level bars
            mic_bar = create_level_bar(mic_db)
            loopback_bar = create_level_bar(loopback_db)

            # Format output
            elapsed = int(time.time() - start_time)
            elapsed_str = f"{elapsed:>4}s"

            # Check for dropouts
            mic_dropout, loopback_dropout = capture.check_for_dropouts()
            dropout_indicator = ""
            if mic_dropout or loopback_dropout:
                dropout_warnings += 1
                dropout_indicator = " ⚠️  DROPOUT!"

            # Print update (overwrite previous line)
            print(f"\r[{elapsed_str}] "
                  f"Mic: {mic_db:>6.1f} dB {mic_bar} | "
                  f"Loop: {loopback_db:>6.1f} dB {loopback_bar}"
                  f"{dropout_indicator}",
                  end="", flush=True)

            frame_count += 1
            time.sleep(0.1)  # 10 Hz update rate

    except KeyboardInterrupt:
        print("\n\nStopped by user")

    # Print summary
    elapsed_total = time.time() - start_time
    print("\n\n" + "=" * 70)
    print("MONITORING SUMMARY")
    print("=" * 70)
    print(f"Duration: {elapsed_total:.1f} seconds")
    print(f"Frames: {frame_count}")
    print(f"Dropout warnings: {dropout_warnings}")
    print(f"Mic frames captured: {status['mic_frames_captured']:,}")
    print(f"Loopback frames captured: {status['loopback_frames_captured']:,}")
    print(f"Mic buffer underruns: {status['mic_buffer_underruns']}")
    print(f"Loopback buffer underruns: {status['loopback_buffer_underruns']}")

    if dropout_warnings == 0:
        print("\n✅ PASS: No dropouts detected!")
    else:
        print(f"\n⚠️  WARNING: {dropout_warnings} dropout(s) detected")


def save_test_clips(capture: DualStreamCapture):
    """Save test clips from both sources."""
    print("\n" + "=" * 70)
    print("SAVING TEST CLIPS")
    print("=" * 70)
    print()

    # Create test_clips directory
    clips_dir = Path("test_clips")
    clips_dir.mkdir(exist_ok=True)

    # Generate filename with timestamp
    timestamp = time.strftime("%Y%m%d_%H%M%S")

    # Save microphone clip
    print("📝 Recording 10-second microphone clip...")
    print("   (Please speak into the microphone)")
    mic_filename = clips_dir / f"mic_test_{timestamp}.wav"
    capture.save_test_clip(str(mic_filename), source="microphone", duration_seconds=10.0)

    # Save loopback clip
    print("\n📝 Recording 10-second loopback clip...")
    print("   (Please play some audio on your system)")
    loopback_filename = clips_dir / f"loopback_test_{timestamp}.wav"
    capture.save_test_clip(str(loopback_filename), source="loopback", duration_seconds=10.0)

    print("\n✅ Test clips saved to test_clips/")
    print(f"   - {mic_filename.name}")
    print(f"   - {loopback_filename.name}")
    print("\nVerify quality by playing these files in your media player.")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Stage 1 Test: Live Audio Level Display",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--no-loopback",
        action="store_true",
        help="Disable loopback capture (microphone only)"
    )
    parser.add_argument(
        "--save-clip",
        action="store_true",
        help="Save 10-second test clips after monitoring"
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=None,
        metavar="N",
        help="Monitor for N seconds (default: continuous)"
    )

    args = parser.parse_args()

    # Display device info
    if not display_device_info():
        print("\n❌ Error: No audio devices found. Cannot proceed.")
        return 1

    # Initialize capture
    print("Initializing audio capture...")
    try:
        capture = DualStreamCapture(sample_rate=16000, buffer_seconds=1.0)
        capture.start()
    except Exception as e:
        print(f"\n❌ Error initializing audio capture: {e}")
        print("\nTroubleshooting:")
        print("  1. Check that your microphone is connected and enabled")
        print("  2. For loopback: Install VB-CABLE or enable 'Stereo Mix'")
        print("  3. Ensure no other application is using the audio devices")
        return 1

    # Wait for buffers to fill
    print("Waiting for buffers to fill...")
    time.sleep(1.5)

    try:
        # Live monitoring
        live_monitoring(capture, duration=args.duration)

        # Save test clips if requested
        if args.save_clip:
            save_test_clips(capture)

    finally:
        # Clean shutdown
        print("\nShutting down audio capture...")
        capture.stop()

    print("\n" + "=" * 70)
    print("Stage 1 Test Complete!")
    print("=" * 70)
    print("\nNext Steps:")
    print("  1. Verify test clips playback cleanly (if saved)")
    print("  2. Run stress test: python stage1_stress_test.py")
    print("  3. If all tests pass, proceed to Stage 2")
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
