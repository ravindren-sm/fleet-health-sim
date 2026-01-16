"""
Audio capture module for SpeechCoach.

This module provides dual-stream audio capture (microphone + loopback)
using Windows WASAPI via the soundcard library.

Stage 1 Implementation:
- Device enumeration
- Dual-stream capture with ring buffers
- Real-time dB level calculation
- Test clip recording
- Dropout detection
"""

import threading
import time
import wave
from collections import deque
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import soundcard as sc


class AudioDevice:
    """Wrapper for soundcard device with metadata."""

    def __init__(self, device: sc.Microphone, device_type: str):
        """
        Initialize audio device wrapper.

        Args:
            device: soundcard Microphone/Speaker object
            device_type: "microphone" or "loopback"
        """
        self.device = device
        self.device_type = device_type
        self.name = device.name
        self.channels = device.channels

    def __repr__(self):
        return f"AudioDevice(name='{self.name}', type='{self.device_type}', channels={self.channels})"


def list_audio_devices() -> Tuple[List[AudioDevice], List[AudioDevice]]:
    """
    List all available audio devices.

    Returns:
        Tuple of (microphones, loopback_devices)
    """
    # Get all microphones (non-loopback)
    mics_raw = sc.all_microphones(include_loopback=False)
    microphones = [AudioDevice(mic, "microphone") for mic in mics_raw]

    # Get all speakers (for loopback)
    speakers_raw = sc.all_speakers()
    loopback_devices = []
    for speaker in speakers_raw:
        try:
            # Create loopback microphone from speaker
            loopback = sc.get_microphone(speaker.name, include_loopback=True)
            loopback_devices.append(AudioDevice(loopback, "loopback"))
        except Exception as e:
            print(f"Warning: Could not create loopback for {speaker.name}: {e}")

    return microphones, loopback_devices


class DualStreamCapture:
    """
    Dual-stream audio capture with ring buffers.

    Captures both microphone and system audio (loopback) simultaneously
    at 16kHz mono (Whisper's native rate).
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        buffer_seconds: float = 1.0,
        mic_device: Optional[sc.Microphone] = None,
        loopback_device: Optional[sc.Microphone] = None
    ):
        """
        Initialize dual-stream capture.

        Args:
            sample_rate: Sample rate in Hz (default: 16000)
            buffer_seconds: Ring buffer duration in seconds
            mic_device: Microphone device (default: system default)
            loopback_device: Loopback device (default: default speaker loopback)
        """
        self.sample_rate = sample_rate
        self.buffer_seconds = buffer_seconds
        self.buffer_size = int(sample_rate * buffer_seconds)

        # Select devices
        if mic_device is None:
            self.mic = sc.default_microphone()
        else:
            self.mic = mic_device

        if loopback_device is None:
            # Get default speaker as loopback
            default_speaker = sc.default_speaker()
            self.loopback = sc.get_microphone(
                default_speaker.name,
                include_loopback=True
            )
        else:
            self.loopback = loopback_device

        # Ring buffers (thread-safe deque with maxlen)
        self.mic_buffer = deque(maxlen=self.buffer_size)
        self.loopback_buffer = deque(maxlen=self.buffer_size)

        # Thread management
        self.running = False
        self.threads: List[threading.Thread] = []
        self.lock = threading.Lock()

        # Statistics
        self.mic_frames_captured = 0
        self.loopback_frames_captured = 0
        self.mic_buffer_underruns = 0
        self.loopback_buffer_underruns = 0

    def _capture_mic(self):
        """Capture thread for microphone (runs in background)."""
        chunk_size = self.sample_rate // 10  # 100ms chunks

        try:
            with self.mic.recorder(samplerate=self.sample_rate, channels=1) as rec:
                print(f"[Audio] Microphone capture started: {self.mic.name}")

                while self.running:
                    try:
                        # Record chunk (blocking)
                        data = rec.record(numframes=chunk_size)

                        # Convert to mono if needed and flatten
                        if data.ndim > 1:
                            data = data.mean(axis=1)
                        data = data.flatten()

                        # Add to ring buffer (thread-safe)
                        with self.lock:
                            self.mic_buffer.extend(data)
                            self.mic_frames_captured += len(data)

                    except Exception as e:
                        print(f"[Audio] Microphone capture error: {e}")
                        time.sleep(0.1)

        except Exception as e:
            print(f"[Audio] Microphone initialization error: {e}")
            self.running = False

    def _capture_loopback(self):
        """Capture thread for system audio loopback (runs in background)."""
        chunk_size = self.sample_rate // 10  # 100ms chunks

        try:
            with self.loopback.recorder(samplerate=self.sample_rate, channels=1) as rec:
                print(f"[Audio] Loopback capture started: {self.loopback.name}")

                while self.running:
                    try:
                        # Record chunk (blocking)
                        data = rec.record(numframes=chunk_size)

                        # Convert to mono if needed and flatten
                        if data.ndim > 1:
                            data = data.mean(axis=1)
                        data = data.flatten()

                        # Add to ring buffer (thread-safe)
                        with self.lock:
                            self.loopback_buffer.extend(data)
                            self.loopback_frames_captured += len(data)

                    except Exception as e:
                        print(f"[Audio] Loopback capture error: {e}")
                        time.sleep(0.1)

        except Exception as e:
            print(f"[Audio] Loopback initialization error: {e}")
            self.running = False

    def start(self):
        """Start both capture threads."""
        if self.running:
            print("[Audio] Capture already running")
            return

        self.running = True

        # Create and start threads
        self.threads = [
            threading.Thread(target=self._capture_mic, daemon=True, name="MicCapture"),
            threading.Thread(target=self._capture_loopback, daemon=True, name="LoopbackCapture")
        ]

        for thread in self.threads:
            thread.start()

        print(f"[Audio] Dual-stream capture started (sample_rate={self.sample_rate}Hz)")

    def stop(self):
        """Stop both capture threads."""
        if not self.running:
            return

        print("[Audio] Stopping capture...")
        self.running = False

        # Wait for threads to finish (with timeout)
        for thread in self.threads:
            thread.join(timeout=2.0)
            if thread.is_alive():
                print(f"[Audio] Warning: Thread {thread.name} did not stop gracefully")

        print("[Audio] Capture stopped")

    def get_levels_db(self) -> Tuple[float, float]:
        """
        Get current audio levels in dBFS for both streams.

        Returns:
            Tuple of (mic_db, loopback_db)
        """
        with self.lock:
            mic_data = np.array(list(self.mic_buffer), dtype=np.float32)
            loopback_data = np.array(list(self.loopback_buffer), dtype=np.float32)

        # Calculate RMS (Root Mean Square)
        mic_rms = np.sqrt(np.mean(mic_data ** 2)) if len(mic_data) > 0 else 0.0
        loopback_rms = np.sqrt(np.mean(loopback_data ** 2)) if len(loopback_data) > 0 else 0.0

        # Convert to dBFS (dB Full Scale)
        # Add small epsilon to avoid log(0)
        mic_db = 20 * np.log10(mic_rms + 1e-10)
        loopback_db = 20 * np.log10(loopback_rms + 1e-10)

        return mic_db, loopback_db

    def get_buffer_status(self) -> dict:
        """
        Get buffer status and statistics.

        Returns:
            Dictionary with buffer information
        """
        with self.lock:
            mic_fill = len(self.mic_buffer) / self.buffer_size
            loopback_fill = len(self.loopback_buffer) / self.buffer_size

        return {
            "mic_buffer_size": len(self.mic_buffer),
            "loopback_buffer_size": len(self.loopback_buffer),
            "mic_buffer_fill_pct": mic_fill * 100,
            "loopback_buffer_fill_pct": loopback_fill * 100,
            "mic_frames_captured": self.mic_frames_captured,
            "loopback_frames_captured": self.loopback_frames_captured,
            "mic_buffer_underruns": self.mic_buffer_underruns,
            "loopback_buffer_underruns": self.loopback_buffer_underruns
        }

    def check_for_dropouts(self) -> Tuple[bool, bool]:
        """
        Check if buffers have underrun (dropouts).

        Returns:
            Tuple of (mic_dropout, loopback_dropout)
        """
        with self.lock:
            # Consider dropout if buffer is less than 90% full
            mic_dropout = len(self.mic_buffer) < (self.buffer_size * 0.9)
            loopback_dropout = len(self.loopback_buffer) < (self.buffer_size * 0.9)

            if mic_dropout:
                self.mic_buffer_underruns += 1
            if loopback_dropout:
                self.loopback_buffer_underruns += 1

        return mic_dropout, loopback_dropout

    def get_audio_chunk(
        self,
        source: str = "microphone",
        duration_seconds: float = 1.0
    ) -> Optional[np.ndarray]:
        """
        Get audio chunk from specified source.

        Args:
            source: "microphone" or "loopback"
            duration_seconds: Duration of chunk to retrieve

        Returns:
            numpy array of audio samples, or None if not enough data
        """
        chunk_size = int(self.sample_rate * duration_seconds)

        with self.lock:
            if source == "microphone":
                if len(self.mic_buffer) < chunk_size:
                    return None
                chunk = np.array(list(self.mic_buffer)[-chunk_size:], dtype=np.float32)
            elif source == "loopback":
                if len(self.loopback_buffer) < chunk_size:
                    return None
                chunk = np.array(list(self.loopback_buffer)[-chunk_size:], dtype=np.float32)
            else:
                raise ValueError(f"Invalid source: {source}. Must be 'microphone' or 'loopback'")

        return chunk

    def save_test_clip(
        self,
        filename: str,
        source: str = "microphone",
        duration_seconds: float = 10.0
    ):
        """
        Record and save a test audio clip.

        Args:
            filename: Output WAV file path
            source: "microphone" or "loopback"
            duration_seconds: Duration to record
        """
        print(f"[Audio] Recording {duration_seconds}s test clip from {source}...")

        # Collect audio over time
        samples = []
        chunks_needed = int(duration_seconds * 10)  # 100ms chunks

        for i in range(chunks_needed):
            time.sleep(0.1)  # Wait for 100ms

            chunk = self.get_audio_chunk(source=source, duration_seconds=0.1)
            if chunk is not None:
                samples.extend(chunk)
            else:
                print(f"[Audio] Warning: Not enough data at chunk {i+1}/{chunks_needed}")

        if not samples:
            print("[Audio] Error: No audio data collected")
            return

        # Convert to numpy array
        samples = np.array(samples, dtype=np.float32)

        # Normalize to prevent clipping
        max_val = np.abs(samples).max()
        if max_val > 0:
            samples = samples / max_val * 0.95  # 95% to leave headroom

        # Convert to 16-bit PCM
        samples_int16 = (samples * 32767).astype(np.int16)

        # Save as WAV
        output_path = Path(filename)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with wave.open(str(output_path), 'wb') as wav:
            wav.setnchannels(1)  # Mono
            wav.setsampwidth(2)  # 16-bit
            wav.setframerate(self.sample_rate)
            wav.writeframes(samples_int16.tobytes())

        file_size = output_path.stat().st_size / 1024  # KB
        print(f"[Audio] Saved to {filename} ({file_size:.1f} KB)")

    def __del__(self):
        """Cleanup: stop capture on destruction."""
        if self.running:
            self.stop()


if __name__ == "__main__":
    # Test device enumeration
    print("=== SpeechCoach Audio Device Enumeration ===\n")

    mics, loopbacks = list_audio_devices()

    print(f"Found {len(mics)} microphone(s):")
    for i, mic in enumerate(mics):
        print(f"  [{i}] {mic.name} ({mic.channels} channels)")

    print(f"\nFound {len(loopbacks)} loopback device(s):")
    for i, loopback in enumerate(loopbacks):
        print(f"  [{i}] {loopback.name} ({loopback.channels} channels)")

    print("\n=== Quick Capture Test ===")
    print("Starting 5-second capture test...")

    capture = DualStreamCapture()
    capture.start()

    # Monitor for 5 seconds
    for i in range(5):
        time.sleep(1)
        mic_db, loopback_db = capture.get_levels_db()
        status = capture.get_buffer_status()

        print(f"[{i+1}s] Mic: {mic_db:>6.1f} dB | Loopback: {loopback_db:>6.1f} dB | "
              f"Buffers: {status['mic_buffer_fill_pct']:.0f}% / {status['loopback_buffer_fill_pct']:.0f}%")

    capture.stop()
    print("\nTest complete!")
