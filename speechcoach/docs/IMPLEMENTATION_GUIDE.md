# SpeechCoach Implementation Guide

## Overview

This guide provides detailed, step-by-step instructions for implementing SpeechCoach across 6 stages. Each stage builds on the previous, with clear completion criteria and decision points.

---

## STAGE 1: Audio Capture Validation

**Duration**: 2-3 hours
**Goal**: Prove reliable dual-stream audio capture without dropouts
**Dependencies**: None

### Objectives
1. Enumerate and select audio devices (microphone + loopback)
2. Capture both streams simultaneously at 16kHz mono
3. Display live audio levels (dBFS) to verify signal quality
4. Save 10-second test clips for quality verification
5. Run 5-minute stress test with zero buffer overruns

### Implementation Steps

#### 1.1 Device Enumeration
```python
# File: src/audio.py

import soundcard as sc

def list_audio_devices():
    """List all available microphones and speakers"""
    print("=== MICROPHONES ===")
    mics = sc.all_microphones(include_loopback=False)
    for i, mic in enumerate(mics):
        print(f"{i}: {mic.name}")

    print("\n=== SPEAKERS (for loopback) ===")
    speakers = sc.all_speakers()
    for i, speaker in enumerate(speakers):
        print(f"{i}: {speaker.name}")

    return mics, speakers

# Test: Run and verify your devices appear
if __name__ == "__main__":
    list_audio_devices()
```

**Validation**: Your microphone and "CABLE Output" (or system default) should be listed.

#### 1.2 Dual-Stream Capture
```python
# File: src/audio.py (continued)

import numpy as np
import threading
from collections import deque

class DualStreamCapture:
    def __init__(self, sample_rate=16000, buffer_seconds=1.0):
        self.sample_rate = sample_rate
        self.buffer_size = int(sample_rate * buffer_seconds)

        # Select devices
        self.mic = sc.default_microphone()
        self.loopback = sc.get_microphone(
            sc.default_speaker().name,
            include_loopback=True
        )

        # Ring buffers (1 second each)
        self.mic_buffer = deque(maxlen=self.buffer_size)
        self.loopback_buffer = deque(maxlen=self.buffer_size)

        self.running = False
        self.threads = []

    def _capture_mic(self):
        with self.mic.recorder(samplerate=self.sample_rate, channels=1) as rec:
            while self.running:
                data = rec.record(numframes=self.sample_rate // 10)  # 100ms chunks
                self.mic_buffer.extend(data.flatten())

    def _capture_loopback(self):
        with self.loopback.recorder(samplerate=self.sample_rate, channels=1) as rec:
            while self.running:
                data = rec.record(numframes=self.sample_rate // 10)
                self.loopback_buffer.extend(data.flatten())

    def start(self):
        self.running = True
        self.threads = [
            threading.Thread(target=self._capture_mic, daemon=True),
            threading.Thread(target=self._capture_loopback, daemon=True)
        ]
        for t in self.threads:
            t.start()

    def stop(self):
        self.running = False
        for t in self.threads:
            t.join(timeout=2.0)

    def get_levels_db(self):
        """Return current dBFS for both streams"""
        mic_data = np.array(self.mic_buffer)
        loopback_data = np.array(self.loopback_buffer)

        mic_rms = np.sqrt(np.mean(mic_data**2)) if len(mic_data) > 0 else 0
        loopback_rms = np.sqrt(np.mean(loopback_data**2)) if len(loopback_data) > 0 else 0

        mic_db = 20 * np.log10(mic_rms + 1e-10)
        loopback_db = 20 * np.log10(loopback_rms + 1e-10)

        return mic_db, loopback_db
```

#### 1.3 Live Audio Level Display
```python
# File: stage1_test.py

import time
from src.audio import DualStreamCapture

def main():
    capture = DualStreamCapture()
    capture.start()

    print("Recording... (Press Ctrl+C to stop)")
    try:
        while True:
            mic_db, loopback_db = capture.get_levels_db()
            print(f"\rMic: {mic_db:>6.1f} dB | Loopback: {loopback_db:>6.1f} dB", end="")
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        capture.stop()

if __name__ == "__main__":
    main()
```

**Validation**:
- Speak into mic → Mic dB should jump from -60dB to -20dB
- Play music → Loopback dB should jump similarly

#### 1.4 Save Test Clips
```python
# File: src/audio.py (add method to DualStreamCapture)

import wave

def save_test_clip(self, duration_seconds=10, filename="test_clip.wav"):
    """Record and save a test clip"""
    print(f"Recording {duration_seconds} seconds...")

    # Collect data
    samples = []
    for _ in range(int(duration_seconds * 10)):  # 10 chunks per second
        time.sleep(0.1)
        # Get last 100ms from buffer
        chunk = np.array(list(self.mic_buffer)[-self.sample_rate//10:])
        samples.extend(chunk)

    # Save as WAV
    samples = np.array(samples, dtype=np.float32)
    samples_int16 = (samples * 32767).astype(np.int16)

    with wave.open(filename, 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)  # 16-bit
        wav.setframerate(self.sample_rate)
        wav.writeframes(samples_int16.tobytes())

    print(f"Saved to {filename}")
```

#### 1.5 Stress Test
```python
# File: stage1_stress_test.py

import time
from src.audio import DualStreamCapture

def stress_test(duration_minutes=5):
    capture = DualStreamCapture()
    capture.start()

    print(f"Stress test: {duration_minutes} minutes")
    start_time = time.time()
    dropout_count = 0

    while time.time() - start_time < duration_minutes * 60:
        # Check if buffers are healthy
        if len(capture.mic_buffer) < capture.buffer_size * 0.9:
            dropout_count += 1
            print(f"Warning: Mic buffer underrun ({len(capture.mic_buffer)} samples)")

        time.sleep(1)
        elapsed = int(time.time() - start_time)
        print(f"\rElapsed: {elapsed}s | Dropouts: {dropout_count}", end="")

    capture.stop()
    print(f"\n\nTest complete: {dropout_count} dropouts")
    return dropout_count == 0

if __name__ == "__main__":
    success = stress_test(duration_minutes=5)
    exit(0 if success else 1)
```

### Completion Criteria
- [ ] Device enumeration works (microphone + loopback visible)
- [ ] Live dB levels update smoothly (10 Hz refresh)
- [ ] Test clips saved successfully and playback cleanly
- [ ] 5-minute stress test: ZERO dropouts
- [ ] Audio quality verified (no clipping, clear speech)

### Troubleshooting

**Problem**: Loopback device not found
**Solution**: Install VB-CABLE or use Windows Stereo Mix (enable in Sound settings)

**Problem**: Buffer underruns during stress test
**Solution**: Increase buffer size to 2 seconds or reduce chunk size to 50ms

**Problem**: Clipping (dB > 0)
**Solution**: Reduce microphone gain in Windows Sound settings

---

## STAGE 2: GPU Whisper Integration

**Duration**: 3-4 hours
**Goal**: Validate CUDA transcription performance in isolation
**Dependencies**: Stage 1 test clips

### Objectives
1. Install and verify faster-whisper with CUDA
2. Benchmark inference time on Stage 1 test clips
3. Integrate Silero VAD for speech detection
4. Measure GPU memory usage
5. **Decision Point**: Keep base.en or switch models

### Implementation Steps

#### 2.1 CUDA Verification
```python
# File: stage2_cuda_test.py

def verify_cuda():
    import torch
    print(f"PyTorch version: {torch.__version__}")
    print(f"CUDA available: {torch.cuda.is_available()}")

    if torch.cuda.is_available():
        print(f"CUDA version: {torch.version.cuda}")
        print(f"Device name: {torch.cuda.get_device_name(0)}")
        print(f"VRAM total: {torch.cuda.get_device_properties(0).total_memory / 1e9:.2f} GB")
    else:
        print("ERROR: CUDA not detected!")
        exit(1)

if __name__ == "__main__":
    verify_cuda()
```

**Validation**: Should print your GPU name and VRAM.

#### 2.2 Load faster-whisper Model
```python
# File: src/engine.py

from faster_whisper import WhisperModel
import time

class TranscriptionEngine:
    def __init__(self, model_name="base.en", device="cuda"):
        print(f"Loading {model_name} on {device}...")
        start = time.time()

        self.model = WhisperModel(
            model_name,
            device=device,
            compute_type="float16",  # Use FP16 for speed
            num_workers=1,
            download_root="./models"  # Cache models locally
        )

        load_time = time.time() - start
        print(f"Model loaded in {load_time:.2f}s")

    def transcribe(self, audio_file):
        """Transcribe audio file, return segments and timing"""
        start = time.time()

        segments, info = self.model.transcribe(
            audio_file,
            language="en",
            vad_filter=False,  # We'll use Silero VAD instead
            beam_size=5
        )

        # Collect all segments
        transcript = []
        for segment in segments:
            transcript.append({
                "start": segment.start,
                "end": segment.end,
                "text": segment.text.strip()
            })

        elapsed = time.time() - start
        return transcript, elapsed
```

#### 2.3 Benchmark on Test Clips
```python
# File: stage2_benchmark.py

from src.engine import TranscriptionEngine
import glob
import wave

def get_audio_duration(wav_file):
    with wave.open(wav_file, 'rb') as wav:
        frames = wav.getnframes()
        rate = wav.getframerate()
        return frames / rate

def benchmark():
    engine = TranscriptionEngine(model_name="base.en", device="cuda")

    test_clips = glob.glob("test_clips/*.wav")
    if not test_clips:
        print("No test clips found! Run Stage 1 first.")
        exit(1)

    results = []
    for clip in test_clips:
        duration = get_audio_duration(clip)
        transcript, elapsed = engine.transcribe(clip)

        latency_ms = (elapsed / duration) * 1000  # ms per second of audio
        results.append({
            "file": clip,
            "duration": duration,
            "elapsed": elapsed,
            "latency_ms_per_sec": latency_ms,
            "transcript": transcript
        })

        print(f"{clip}: {latency_ms:.1f} ms/sec | {transcript[0]['text'][:50]}...")

    avg_latency = sum(r["latency_ms_per_sec"] for r in results) / len(results)
    print(f"\n=== BENCHMARK RESULTS ===")
    print(f"Average latency: {avg_latency:.1f} ms per second of audio")
    print(f"Target: <100 ms/sec")

    if avg_latency < 100:
        print("✓ PASS: Proceed with base.en")
    else:
        print("✗ FAIL: Consider distil-whisper or int8 quantization")

if __name__ == "__main__":
    benchmark()
```

**Validation**: Average latency should be <100ms/sec.

#### 2.4 Integrate Silero VAD
```python
# File: src/vad.py

import torch
import numpy as np

class SileroVAD:
    def __init__(self, sample_rate=16000):
        self.sample_rate = sample_rate
        # Load Silero VAD model
        self.model, utils = torch.hub.load(
            repo_or_dir='snakers4/silero-vad',
            model='silero_vad',
            force_reload=False
        )
        self.get_speech_timestamps = utils[0]

    def is_speech(self, audio_chunk):
        """
        Detect if audio chunk contains speech.

        Args:
            audio_chunk: numpy array, float32, shape (samples,)

        Returns:
            bool: True if speech detected
        """
        # Convert to torch tensor
        audio_tensor = torch.from_numpy(audio_chunk).float()

        # Get speech timestamps
        speech_timestamps = self.get_speech_timestamps(
            audio_tensor,
            self.model,
            sampling_rate=self.sample_rate,
            threshold=0.5  # Confidence threshold
        )

        return len(speech_timestamps) > 0
```

#### 2.5 GPU Memory Monitoring
```python
# File: src/utils.py

import pynvml

class GPUMonitor:
    def __init__(self, device_index=0):
        pynvml.nvmlInit()
        self.handle = pynvml.nvmlDeviceGetHandleByIndex(device_index)

    def get_memory_usage(self):
        """Return VRAM usage in MB and percentage"""
        mem_info = pynvml.nvmlDeviceGetMemoryInfo(self.handle)
        used_mb = mem_info.used / 1e6
        total_mb = mem_info.total / 1e6
        used_pct = (mem_info.used / mem_info.total) * 100

        return used_mb, total_mb, used_pct

    def check_critical(self, threshold=90):
        """Return True if VRAM usage exceeds threshold"""
        _, _, used_pct = self.get_memory_usage()
        return used_pct > threshold
```

### Completion Criteria
- [ ] CUDA detected and GPU name printed
- [ ] faster-whisper model loads successfully
- [ ] Benchmark: <100ms latency per second of audio
- [ ] VRAM usage: <3GB during transcription
- [ ] Silero VAD accurately detects speech vs silence
- [ ] **Decision made**: Keep base.en or switch model

### Decision Point: Model Selection

| Latency (ms/sec) | Action |
|------------------|--------|
| <80 | Keep base.en (optimal) |
| 80-100 | Keep base.en (acceptable) |
| 100-150 | Try int8 quantization: `compute_type="int8"` |
| >150 | Switch to distil-whisper: `distil-medium.en` |

---

## STAGE 3: Multiprocess Pipeline

**Duration**: 4-6 hours
**Goal**: Integrate audio + transcription without UI
**Dependencies**: Stages 1 & 2

### Objectives
1. Implement Process A (audio capture → queue)
2. Implement Process B (dequeue → transcribe → log)
3. Test queue backpressure handling
4. Implement graceful shutdown (Ctrl+C)
5. Validate failure modes

### Implementation Steps

#### 3.1 Process A (Audio Capture)
```python
# File: src/audio_process.py

import multiprocessing as mp
import numpy as np
import time

def audio_capture_process(audio_queue, shutdown_event, config):
    """
    Process A: Capture audio and push to queue.

    This function runs in a separate process.
    """
    # Import here to avoid CUDA serialization issues
    from src.audio import DualStreamCapture
    from src.vad import SileroVAD

    print("[Process A] Starting audio capture...")

    # Initialize
    capture = DualStreamCapture(sample_rate=config["sample_rate"])
    vad = SileroVAD(sample_rate=config["sample_rate"])
    capture.start()

    dropped_chunks = 0
    processed_chunks = 0

    try:
        while not shutdown_event.is_set():
            # Get 1 second of audio from mic buffer
            audio_chunk = np.array(list(capture.mic_buffer))

            if len(audio_chunk) < config["sample_rate"]:
                time.sleep(0.1)
                continue

            # VAD gate
            is_speech = vad.is_speech(audio_chunk)

            if is_speech:
                # Package data (must be picklable!)
                chunk_data = {
                    "data": audio_chunk.copy(),  # numpy array
                    "timestamp": time.time(),
                    "source": "microphone"
                }

                try:
                    audio_queue.put(chunk_data, timeout=0.1)
                    processed_chunks += 1
                except mp.queues.Full:
                    dropped_chunks += 1
                    print(f"[Process A] Queue full, dropped chunk (total: {dropped_chunks})")

            time.sleep(0.5)  # Check every 500ms

    finally:
        capture.stop()
        print(f"[Process A] Shutdown. Processed: {processed_chunks}, Dropped: {dropped_chunks}")
```

#### 3.2 Process B (Transcription Engine)
```python
# File: src/engine_process.py

import multiprocessing as mp
import time

def transcription_process(audio_queue, result_pipe, shutdown_event, config):
    """
    Process B: Dequeue audio, transcribe, send results.

    This function runs in a separate process.
    CRITICAL: Import CUDA libraries HERE, not at top level.
    """
    # Import INSIDE process (Windows spawn requirement)
    from src.engine import TranscriptionEngine
    from src.utils import calculate_wpm

    print("[Process B] Loading Whisper model...")
    engine = TranscriptionEngine(
        model_name=config["model_name"],
        device="cuda"
    )

    transcription_count = 0

    try:
        while not shutdown_event.is_set():
            try:
                # Dequeue with timeout
                chunk_data = audio_queue.get(timeout=1.0)
            except mp.queues.Empty:
                continue

            # Transcribe
            start = time.time()
            # Note: faster-whisper expects file path or numpy array
            # For real-time, we'll use a temp WAV file
            import tempfile
            import wave
            import numpy as np

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                with wave.open(tmp.name, 'wb') as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(config["sample_rate"])
                    audio_int16 = (chunk_data["data"] * 32767).astype(np.int16)
                    wav.writeframes(audio_int16.tobytes())

                transcript, _ = engine.transcribe(tmp.name)

            elapsed = time.time() - start

            if transcript:
                text = " ".join([seg["text"] for seg in transcript])
                wpm = calculate_wpm(text, duration=1.0)

                result = {
                    "text": text,
                    "timestamp": chunk_data["timestamp"],
                    "wpm": wpm,
                    "latency_ms": elapsed * 1000
                }

                result_pipe.send(result)
                transcription_count += 1

                print(f"[Process B] [{transcription_count}] {text} (WPM: {wpm:.0f}, {elapsed*1000:.0f}ms)")

    finally:
        print(f"[Process B] Shutdown. Transcribed: {transcription_count} chunks")
```

#### 3.3 Main Orchestration
```python
# File: main.py

import multiprocessing as mp
import signal
import sys
import time

def main():
    # CRITICAL: Set spawn method for Windows
    mp.set_start_method('spawn', force=True)

    # Configuration
    config = {
        "sample_rate": 16000,
        "model_name": "base.en"
    }

    # Shared state
    audio_queue = mp.Queue(maxsize=10)  # Backpressure after 10 chunks
    result_pipe_recv, result_pipe_send = mp.Pipe(duplex=False)
    shutdown_event = mp.Event()

    # Signal handler
    def signal_handler(signum, frame):
        print("\n[Main] Shutdown signal received")
        shutdown_event.set()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    # Start processes
    from src.audio_process import audio_capture_process
    from src.engine_process import transcription_process

    process_a = mp.Process(
        target=audio_capture_process,
        args=(audio_queue, shutdown_event, config)
    )

    process_b = mp.Process(
        target=transcription_process,
        args=(audio_queue, result_pipe_send, shutdown_event, config)
    )

    process_a.start()
    process_b.start()

    print("[Main] All processes started. Press Ctrl+C to stop.")

    try:
        while not shutdown_event.is_set():
            # Check for results
            if result_pipe_recv.poll(timeout=0.1):
                result = result_pipe_recv.recv()
                # In Stage 4, we'll send this to UI
                # For now, just print
                print(f"[Main] Result: {result['text']}")

            time.sleep(0.1)

    finally:
        # Graceful shutdown
        print("[Main] Waiting for processes to stop...")
        process_a.join(timeout=2.0)
        process_b.join(timeout=2.0)

        if process_a.is_alive():
            print("[Main] Process A did not stop, terminating")
            process_a.terminate()

        if process_b.is_alive():
            print("[Main] Process B did not stop, terminating")
            process_b.terminate()

        print("[Main] Shutdown complete")

if __name__ == "__main__":
    main()
```

### Completion Criteria
- [ ] Both processes start successfully
- [ ] Audio chunks flow through queue (check logs)
- [ ] Transcriptions appear in console with WPM
- [ ] Queue backpressure works (slow down Process B artificially)
- [ ] Ctrl+C gracefully stops both processes within 2 seconds
- [ ] Failure test: Disconnect mic → system recovers
- [ ] Failure test: Kill Process B → Process A continues
- [ ] 30-minute continuous run with no crashes

---

## STAGE 4: Basic PyQt6 UI

**Duration**: 4-5 hours
**Goal**: Add real-time visualization without coaching
**Dependencies**: Stage 3

### Implementation Steps

#### 4.1 Basic PyQt6 Window
```python
# File: src/ui.py

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QTextEdit, QProgressBar, QLabel
)
from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QTextCursor, QColor
import sys

class SpeechCoachUI(QMainWindow):
    def __init__(self, result_pipe):
        super().__init__()
        self.result_pipe = result_pipe
        self.setWindowTitle("SpeechCoach - Real-time Feedback")
        self.setGeometry(100, 100, 800, 600)

        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # WPM Gauge
        self.wpm_label = QLabel("WPM: --")
        self.wpm_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.wpm_label)

        self.wpm_bar = QProgressBar()
        self.wpm_bar.setMaximum(250)  # 250 WPM max
        self.wpm_bar.setFormat("%v WPM")
        layout.addWidget(self.wpm_bar)

        # Transcript area
        self.transcript = QTextEdit()
        self.transcript.setReadOnly(True)
        layout.addWidget(self.transcript)

        # Timer to check pipe
        self.timer = QTimer()
        self.timer.timeout.connect(self.check_results)
        self.timer.start(16)  # 60 FPS

        self.utterance_count = 0
        self.wpm_history = []  # Last 10 seconds

    def check_results(self):
        """Check pipe for new transcription results"""
        if self.result_pipe.poll():
            result = self.result_pipe.recv()
            self.add_utterance(result)

    def add_utterance(self, result):
        """Add new utterance to transcript"""
        self.utterance_count += 1

        # Color code by speaker
        color = "blue" if result.get("source") == "microphone" else "gray"

        html = f'<p><span style="color: {color};">[Me {self.utterance_count}]</span> {result["text"]}</p>'

        self.transcript.append(html)

        # Auto-scroll
        cursor = self.transcript.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.transcript.setTextCursor(cursor)

        # Update WPM
        self.wpm_history.append(result["wpm"])
        if len(self.wpm_history) > 10:
            self.wpm_history.pop(0)

        avg_wpm = sum(self.wpm_history) / len(self.wpm_history)
        self.wpm_bar.setValue(int(avg_wpm))
        self.wpm_label.setText(f"WPM: {avg_wpm:.0f}")

def run_ui(result_pipe):
    """Run UI in main thread (Qt requirement)"""
    app = QApplication(sys.argv)
    window = SpeechCoachUI(result_pipe)
    window.show()
    sys.exit(app.exec())
```

#### 4.2 Integrate UI with Main
```python
# File: main.py (update)

# Replace the result checking loop with:
try:
    # Run UI in main thread
    from src.ui import run_ui
    run_ui(result_pipe_recv)
except KeyboardInterrupt:
    shutdown_event.set()
```

### Completion Criteria
- [ ] UI window opens and displays correctly
- [ ] Transcripts appear in real-time (blue text for user)
- [ ] WPM gauge updates smoothly
- [ ] Auto-scroll works (always shows latest)
- [ ] UI remains responsive at 200+ WPM (test with fast speech)
- [ ] No frame drops (check with 60 FPS target)

---

## STAGE 5: LLM Coaching Integration

**Duration**: 5-6 hours
**Goal**: Add intelligent feedback using Groq API
**Dependencies**: Stage 4

### Implementation Steps

#### 5.1 Groq API Client
```python
# File: src/coaching.py

from groq import Groq
import json

class CoachingEngine:
    def __init__(self, api_key):
        self.client = Groq(api_key=api_key)
        self.model = "mixtral-8x7b-32768"  # Fast model

    def analyze_transcript(self, transcript_window):
        """
        Analyze 15-second transcript window.

        Args:
            transcript_window: List of {"text": str, "wpm": float, "timestamp": float}

        Returns:
            {"advice": str, "reason": str} or None
        """
        # Calculate metrics
        full_text = " ".join([u["text"] for u in transcript_window])
        avg_wpm = sum([u["wpm"] for u in transcript_window]) / len(transcript_window)
        filler_words = self._count_filler_words(full_text)

        # Prompt
        prompt = f"""Analyze this speech excerpt:

Transcript: "{full_text}"
Average WPM: {avg_wpm:.0f}
Filler words: {filler_words}

If the speaker has issues (WPM >180 or filler words >10%), return JSON:
{{"advice": "SLOW DOWN" or "REDUCE FILLERS", "reason": "brief explanation"}}

If everything is good, return:
{{"advice": null, "reason": null}}
"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=100
            )

            result = json.loads(response.choices[0].message.content)
            return result

        except Exception as e:
            print(f"[Coaching] API error: {e}")
            # Fallback to local heuristics
            return self._local_heuristics(avg_wpm, filler_words)

    def _local_heuristics(self, avg_wpm, filler_words):
        """Fallback when API fails"""
        if avg_wpm > 180:
            return {"advice": "SLOW DOWN", "reason": f"Speaking at {avg_wpm:.0f} WPM (target <180)"}
        elif filler_words > 5:
            return {"advice": "REDUCE FILLERS", "reason": f"{filler_words} filler words detected"}
        else:
            return {"advice": None, "reason": None}

    def _count_filler_words(self, text):
        fillers = ["um", "uh", "like", "you know", "sort of", "kind of"]
        count = 0
        text_lower = text.lower()
        for filler in fillers:
            count += text_lower.count(filler)
        return count
```

#### 5.2 Integrate into Process B
```python
# File: src/engine_process.py (update)

# Add to transcription_process:
from src.coaching import CoachingEngine

# Initialize coaching (import API key from config)
coach = CoachingEngine(api_key=config["groq_api_key"])

# Keep sliding window (15 seconds)
transcript_window = []

# Inside main loop, after transcription:
result["coaching_advice"] = None

transcript_window.append({
    "text": text,
    "wpm": wpm,
    "timestamp": chunk_data["timestamp"]
})

# Keep only last 15 seconds
transcript_window = [
    u for u in transcript_window
    if chunk_data["timestamp"] - u["timestamp"] < 15
]

# Check if window is complete
if len(transcript_window) >= 5:  # At least 5 utterances
    # Async call to avoid blocking
    import threading

    def analyze_async():
        advice = coach.analyze_transcript(transcript_window)
        if advice["advice"]:
            result["coaching_advice"] = advice
            result_pipe.send(result)  # Send again with advice

    threading.Thread(target=analyze_async, daemon=True).start()
```

#### 5.3 Toast Notification in UI
```python
# File: src/ui.py (add to SpeechCoachUI)

from PyQt6.QtWidgets import QLabel
from PyQt6.QtCore import QTimer, QPropertyAnimation, QPoint

class ToastNotification(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet("""
            QLabel {
                background-color: rgba(255, 165, 0, 200);
                color: white;
                padding: 20px;
                border-radius: 10px;
                font-size: 18px;
                font-weight: bold;
            }
        """)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()

    def show_advice(self, advice, reason):
        self.setText(f"{advice}\n\n{reason}")
        self.adjustSize()

        # Position at top center
        parent_rect = self.parent().rect()
        self.move(
            (parent_rect.width() - self.width()) // 2,
            50
        )

        self.show()

        # Fade out after 3 seconds
        QTimer.singleShot(3000, self.hide)

# In SpeechCoachUI.__init__:
self.toast = ToastNotification(self)

# In add_utterance:
if "coaching_advice" in result and result["coaching_advice"]:
    advice = result["coaching_advice"]
    if advice["advice"]:
        self.toast.show_advice(advice["advice"], advice["reason"])
```

### Completion Criteria
- [ ] Groq API client initializes successfully
- [ ] 15-second windows accumulate correctly
- [ ] Coaching advice appears as toast notification
- [ ] Toast fades after 3 seconds
- [ ] Transcription continues unblocked during API calls
- [ ] Fallback to local heuristics when API fails

---

## STAGE 6: Polish & Edge Cases

**Duration**: 6-8 hours
**Goal**: Production-ready application
**Dependencies**: Stage 5

### Features to Add

#### 6.1 Settings Panel
```python
# File: src/ui.py (add to SpeechCoachUI)

from PyQt6.QtWidgets import QDialog, QFormLayout, QLineEdit, QSpinBox
from PyQt6.QtCore import QSettings

class SettingsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Settings")

        layout = QFormLayout(self)

        # Model selection
        self.model_input = QLineEdit()
        layout.addRow("Whisper Model:", self.model_input)

        # WPM threshold
        self.wpm_threshold = QSpinBox()
        self.wpm_threshold.setRange(100, 250)
        layout.addRow("WPM Threshold:", self.wpm_threshold)

        # API key
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("Groq API Key:", self.api_key_input)

        # Load from QSettings
        self.load_settings()

    def load_settings(self):
        settings = QSettings("SpeechCoach", "Settings")
        self.model_input.setText(settings.value("model", "base.en"))
        self.wpm_threshold.setValue(int(settings.value("wpm_threshold", 180)))
        # API key should be in secrets.yaml, not QSettings

    def save_settings(self):
        settings = QSettings("SpeechCoach", "Settings")
        settings.setValue("model", self.model_input.text())
        settings.setValue("wpm_threshold", self.wpm_threshold.value())
```

#### 6.2 Transcript Logging
```python
# File: src/utils.py

import logging
from logging.handlers import RotatingFileHandler

def setup_transcript_logger():
    """Set up rotating file logger for transcripts"""
    logger = logging.getLogger("transcript")
    logger.setLevel(logging.INFO)

    handler = RotatingFileHandler(
        "logs/transcript.log",
        maxBytes=10*1024*1024,  # 10 MB
        backupCount=5
    )

    formatter = logging.Formatter(
        '%(asctime)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)

    return logger

# In engine_process.py:
transcript_logger = setup_transcript_logger()
transcript_logger.info(f"[WPM: {wpm:.0f}] {text}")
```

#### 6.3 GPU Monitoring
```python
# File: src/engine_process.py (add to loop)

from src.utils import GPUMonitor

gpu_monitor = GPUMonitor()

# Check every 60 seconds
last_check = time.time()

if time.time() - last_check > 60:
    used_mb, total_mb, used_pct = gpu_monitor.get_memory_usage()
    print(f"[Process B] VRAM: {used_mb:.0f}/{total_mb:.0f} MB ({used_pct:.1f}%)")

    if used_pct > 90:
        print("[Process B] WARNING: VRAM usage critical!")

    last_check = time.time()
```

#### 6.4 Device Hot-Swap Handling
```python
# File: src/audio.py (update DualStreamCapture)

def _capture_mic(self):
    while self.running:
        try:
            with self.mic.recorder(samplerate=self.sample_rate, channels=1) as rec:
                while self.running:
                    data = rec.record(numframes=self.sample_rate // 10)
                    self.mic_buffer.extend(data.flatten())
        except Exception as e:
            print(f"[Audio] Mic error: {e}. Reconnecting in 5s...")
            time.sleep(5)
            # Try to reconnect
            try:
                self.mic = sc.default_microphone()
            except:
                print("[Audio] Failed to reconnect mic")
```

### Completion Criteria
- [ ] Settings panel opens and saves preferences
- [ ] Transcript logged to rotating file
- [ ] GPU VRAM monitored every 60s
- [ ] Device hot-swap doesn't crash system
- [ ] 1-hour real-world test session successful
- [ ] All error paths handled gracefully

---

## Production Deployment

### Pre-Launch Checklist
- [ ] All 6 stages completed
- [ ] 1-hour stress test passed
- [ ] User testing (3 users, 30 minutes each)
- [ ] Documentation complete (README, ARCHITECTURE)
- [ ] Dependencies locked (requirements.txt)
- [ ] Installer created (PyInstaller or similar)

### Known Limitations (Document)
- Windows-only (WASAPI loopback)
- Requires NVIDIA GPU with CUDA 11.8+
- Groq API required for advanced coaching (fallback available)
- Single-language support (English only)

### Future Roadmap
See ARCHITECTURE.md for Phase 2 and 3 features.

---

## Summary

This guide provides a complete roadmap from zero to production-ready SpeechCoach. Each stage builds incrementally, with clear validation criteria. Follow the stages in order, and don't skip the testing steps—they catch issues early.

Good luck building! 🎤🚀
