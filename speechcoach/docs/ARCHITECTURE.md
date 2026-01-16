# SpeechCoach Architecture

## Executive Summary

**SpeechCoach** is a Windows application providing real-time speaking feedback using GPU-accelerated Whisper transcription and LLM analysis. The system achieves <100ms transcription latency and <500ms end-to-end feedback through a multiprocess architecture optimized for Windows CUDA environments.

## Hardware Requirements

- **OS**: Windows 10/11 (x64)
- **CPU**: Intel multicore (4+ cores recommended)
- **GPU**: NVIDIA GPU with CUDA 11.8+ and 8GB+ VRAM
- **RAM**: 8GB minimum, 16GB recommended
- **Audio**: Microphone + audio output device (for WASAPI loopback)

## Performance Targets

| Metric | Target | Measurement Method |
|--------|--------|-------------------|
| Transcription Latency | <100ms per second of audio | GPU inference time |
| End-to-End Feedback | <500ms from speech to advice | Timestamp diff (speech → UI update) |
| Audio Dropout Rate | 0% over 1-hour session | Buffer overrun counter |
| UI Responsiveness | 60 FPS | Frame time monitoring |
| GPU Memory Usage | <3GB VRAM | nvidia-smi polling |

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           SPEECHCOACH SYSTEM                             │
├─────────────────────────────────────────────────────────────────────────┤
│                                                                          │
│  ┌────────────────────────────────────────────────────────────────┐    │
│  │  PROCESS A: Audio Capture (High Priority)                       │    │
│  │                                                                  │    │
│  │  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │    │
│  │  │  Microphone  │    │   WASAPI     │    │   Silero     │      │    │
│  │  │   Capture    │───▶│  Loopback    │───▶│     VAD      │      │    │
│  │  │  (soundcard) │    │  (System)    │    │   Gating     │      │    │
│  │  └──────────────┘    └──────────────┘    └──────┬───────┘      │    │
│  │         │                   │                     │              │    │
│  │         └───────────────────┴─────────────────────┘              │    │
│  │                             │                                    │    │
│  │                             ▼                                    │    │
│  │                    ┌─────────────────┐                           │    │
│  │                    │  Ring Buffer    │                           │    │
│  │                    │  (1 sec, 16kHz) │                           │    │
│  │                    └────────┬────────┘                           │    │
│  │                             │                                    │    │
│  │                             ▼                                    │    │
│  │                    multiprocessing.Queue                         │    │
│  │                    (maxsize=10, backpressure)                    │    │
│  └──────────────────────────────────┬───────────────────────────────┘    │
│                                     │                                    │
│                                     │ AudioChunk (pickled numpy)         │
│                                     ▼                                    │
│  ┌────────────────────────────────────────────────────────────────┐    │
│  │  PROCESS B: Transcription Engine (GPU-bound)                    │    │
│  │                                                                  │    │
│  │  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │    │
│  │  │  Dequeue     │    │ faster-whisper│    │   Groq API   │      │    │
│  │  │  Audio       │───▶│  (CUDA fp16)  │───▶│   Client     │      │    │
│  │  │  Chunks      │    │  base.en      │    │  (async)     │      │    │
│  │  └──────────────┘    └──────────────┘    └──────────────┘      │    │
│  │         │                   │                     │              │    │
│  │         │  Transcription    │  Coaching Window    │              │    │
│  │         ▼                   ▼                     ▼              │    │
│  │    ┌─────────────────────────────────────────────────┐          │    │
│  │    │  State Manager                                   │          │    │
│  │    │  - WPM calculator (rolling 10s)                 │          │    │
│  │    │  - 15s sliding window for LLM context          │          │    │
│  │    │  - Speaker diarization (mic vs system)         │          │    │
│  │    └────────────────────┬────────────────────────────┘          │    │
│  │                         │                                        │    │
│  │                         ▼                                        │    │
│  │                multiprocessing.Pipe                              │    │
│  │                (TranscriptUpdate messages)                       │    │
│  └──────────────────────────────────┬───────────────────────────────┘    │
│                                     │                                    │
│                                     │ TranscriptUpdate (pickled dict)    │
│                                     ▼                                    │
│  ┌────────────────────────────────────────────────────────────────┐    │
│  │  PROCESS C: PyQt6 UI (Main Thread)                              │    │
│  │                                                                  │    │
│  │  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐      │    │
│  │  │  Transcript  │    │   WPM Gauge  │    │   Toast      │      │    │
│  │  │  ScrollArea  │    │  (QProgress) │    │   Overlay    │      │    │
│  │  │  (last 50)   │    │  (10s roll)  │    │  (3s fade)   │      │    │
│  │  └──────────────┘    └──────────────┘    └──────────────┘      │    │
│  │         │                   │                     │              │    │
│  │         └───────────────────┴─────────────────────┘              │    │
│  │                             │                                    │    │
│  │                             ▼                                    │    │
│  │                    ┌─────────────────┐                           │    │
│  │                    │  Settings Panel │                           │    │
│  │                    │  - Model config │                           │    │
│  │                    │  - WPM thresholds                          │    │
│  │                    │  - API keys     │                           │    │
│  │                    └─────────────────┘                           │    │
│  └──────────────────────────────────────────────────────────────────┘    │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
```

## Process Communication Protocol

### AudioChunk (Process A → Process B)
```python
@dataclass
class AudioChunk:
    data: np.ndarray        # (samples,) float32, -1.0 to 1.0
    sample_rate: int        # Always 16000 Hz
    timestamp: float        # Unix timestamp
    source: str             # "microphone" | "system"
    is_speech: bool         # VAD gate result
```

### TranscriptUpdate (Process B → Process C)
```python
@dataclass
class TranscriptUpdate:
    text: str               # Transcribed utterance
    speaker: str            # "Me" | "System"
    timestamp: float        # Unix timestamp
    wpm: float              # Words per minute (rolling 10s)
    confidence: float       # Whisper confidence [0, 1]
    coaching_advice: Optional[str]  # LLM feedback (if triggered)
```

## Data Flow Sequence

### Nominal Path (No Coaching Triggered)
```
1. User speaks → Mic captures audio @ 16kHz
2. Soundcard fills 1-second ring buffer
3. VAD analyzes buffer → is_speech=True
4. Buffer pushed to Queue (Process A → B)
5. Process B dequeues within 10ms
6. faster-whisper transcribes in 80ms (0.8x realtime)
7. WPM calculated (rolling 10s window)
8. TranscriptUpdate sent via Pipe (Process B → C)
9. UI receives update, renders within 16ms (60 FPS)
10. Total latency: ~110ms (capture + transcribe + render)
```

### Coaching Path (15-second window complete)
```
1-8. [Same as above]
9. Process B detects 15s window complete
10. Async Groq API call spawned (doesn't block transcription)
11. LLM analyzes transcript: {wpm: 185, filler_count: 8}
12. Returns: {"advice": "SLOW DOWN", "reason": "..."}
13. TranscriptUpdate with coaching_advice sent to UI
14. UI displays toast notification (3-second fade)
15. Total advice latency: ~450ms (250ms API + 200ms overhead)
```

## Critical Implementation Details

### Windows Multiprocessing Constraints
```python
# REQUIRED: Set spawn method explicitly (Windows default)
if __name__ == "__main__":
    multiprocessing.set_start_method('spawn')  # Force explicit

# REQUIRED: Import CUDA libraries INSIDE process target functions
def transcription_process(queue_in, pipe_out):
    # Import here, NOT at top of file
    from faster_whisper import WhisperModel
    model = WhisperModel("base.en", device="cuda", compute_type="float16")
    # ... rest of process logic

# REASON: Windows spawn creates new Python interpreter
# Top-level CUDA imports fail to serialize across process boundary
```

### Queue Backpressure Handling
```python
# Process A (Audio Capture)
try:
    audio_queue.put(chunk, timeout=0.1)  # Non-blocking with timeout
except queue.Full:
    dropped_chunks_counter.increment()
    log.warning("Queue full, dropping audio chunk")
    # Continue capturing (don't block audio thread)

# Process B (Engine)
while running:
    try:
        chunk = audio_queue.get(timeout=1.0)
        # Process chunk...
    except queue.Empty:
        continue  # Check running flag, loop again
```

### GPU Memory Management
```python
# Explicit model configuration
model = WhisperModel(
    "base.en",
    device="cuda",
    compute_type="float16",  # Halves VRAM vs float32
    num_workers=1,           # Single worker (audio is sequential)
    download_root="./models" # Local cache (avoid re-download)
)

# Periodic VRAM check (every 60s)
import pynvml
pynvml.nvmlInit()
handle = pynvml.nvmlDeviceGetHandleByIndex(0)
mem_info = pynvml.nvmlDeviceGetMemoryInfo(handle)
vram_used_pct = (mem_info.used / mem_info.total) * 100
if vram_used_pct > 90:
    log.error("VRAM usage critical: {vram_used_pct:.1f}%")
```

### Graceful Shutdown Protocol
```python
# main.py
def signal_handler(signum, frame):
    log.info("Shutdown signal received")
    shutdown_event.set()  # Shared multiprocessing.Event

# Each process checks shutdown_event in main loop
while not shutdown_event.is_set():
    # ... process work

# Process termination with timeout
process_a.join(timeout=2.0)
if process_a.is_alive():
    log.warning("Process A didn't stop, terminating")
    process_a.terminate()
```

## Stage Dependency Graph

```
STAGE 1 (Audio Capture)
    │
    ├─ Validates: Audio device enumeration
    ├─ Validates: Buffer management without dropouts
    ├─ Validates: WASAPI loopback works on target system
    │
    ▼
STAGE 2 (GPU Whisper)
    │
    ├─ Validates: CUDA installation correct
    ├─ Validates: Transcription latency acceptable
    ├─ Validates: VRAM usage within budget
    ├─ DECISION POINT: base.en vs distil-whisper
    │
    ▼
STAGE 3 (Multiprocess Pipeline)
    │
    ├─ Integrates: Stage 1 + Stage 2
    ├─ Validates: Queue backpressure handling
    ├─ Validates: Process shutdown reliability
    ├─ Validates: Failure modes (device disconnect, GPU crash)
    │
    ▼
STAGE 4 (Basic UI)
    │
    ├─ Adds: PyQt6 visualization layer
    ├─ Validates: UI remains responsive at high WPM
    ├─ Validates: Pipe communication doesn't block
    │
    ▼
STAGE 5 (LLM Coaching)
    │
    ├─ Adds: Groq API integration
    ├─ Validates: Async API calls don't block transcription
    ├─ Validates: Fallback to local heuristics on API failure
    │
    ▼
STAGE 6 (Polish)
    │
    ├─ Adds: Settings persistence
    ├─ Adds: Transcript logging
    ├─ Adds: GPU monitoring
    ├─ Validates: Production readiness
    │
    ▼
PRODUCTION
```

## Testing Strategy

### Stage 1 Tests
```python
def test_audio_capture_no_dropouts():
    """Run for 5 minutes, assert zero buffer overruns"""
    capture = AudioCapture()
    capture.start()
    time.sleep(300)  # 5 minutes
    capture.stop()
    assert capture.dropped_frames == 0

def test_audio_device_hot_swap():
    """Disconnect/reconnect mic mid-capture"""
    # Simulate USB disconnect
    # Assert: System recovers or gracefully degrades
```

### Stage 2 Tests
```python
def test_gpu_inference_latency():
    """Process 10 test clips, measure latency"""
    model = WhisperModel("base.en", device="cuda")
    latencies = []
    for clip in test_clips:
        start = time.perf_counter()
        segments, _ = model.transcribe(clip)
        latency = time.perf_counter() - start
        latencies.append(latency / clip.duration)  # Normalize
    assert np.percentile(latencies, 95) < 0.10  # <100ms per second
```

### Stage 3 Tests
```python
def test_queue_backpressure():
    """Slow down Process B, assert audio doesn't block"""
    # Artificially delay dequeue in Process B
    # Assert: Process A continues capturing
    # Assert: Queue drops oldest items

def test_graceful_shutdown():
    """Send SIGINT, assert clean stop within 2 seconds"""
    # Start all processes
    # time.sleep(10)
    # os.kill(main_pid, signal.SIGINT)
    # Assert: All processes terminated within 2s
```

### Stage 5 Tests
```python
def test_groq_api_failure():
    """Mock API 500 error, assert fallback to local heuristics"""
    with mock.patch('groq.Client.chat.completions.create') as mock_api:
        mock_api.side_effect = APIError("Rate limit")
        # Trigger coaching window
        # Assert: UI receives advice from fallback logic
```

## Performance Optimization Opportunities

### If Stage 2 Latency Exceeds Target (>100ms/sec)
1. **Model Swap**: Try `distil-whisper/distil-large-v3` (30% faster)
2. **Batch Processing**: Accumulate 2-3 chunks before inference
3. **int8 Quantization**: `compute_type="int8"` (50% faster, minor accuracy loss)
4. **GPU Upgrade**: Recommend RTX 4070+ (2x faster than RTX 3060)

### If UI Frame Rate Drops (<60 FPS)
1. **Debounce Updates**: Only render every 50ms (20 updates/sec)
2. **Offload Rendering**: Use QThreadPool for text formatting
3. **Limit Transcript History**: Cap at 50 utterances (current design)

### If VRAM Usage Exceeds Budget (>3GB)
1. **Model Downgrade**: Switch from `base.en` to `tiny.en` (5x smaller)
2. **Reduce Batch Size**: Process 0.5s chunks instead of 1s
3. **Model Unloading**: Unload Whisper when idle for >60s

## Security Considerations

### Audio Privacy
- No audio data leaves the local machine (except LLM transcript text)
- User must consent to Groq API sending anonymized transcripts
- Option to disable cloud features (local heuristics only)

### API Key Management
- Keys stored in `config/secrets.yaml` (gitignored)
- Never logged or displayed in plaintext
- Encrypted at rest using Windows DPAPI (future enhancement)

### Dependency Auditing
```bash
# Regular security scans
pip-audit  # Check for CVEs in dependencies
bandit -r src/  # Static security analysis
```

## Deployment Checklist

### Development Environment Setup
```bash
# 1. Clone repository
git clone <repo-url> speechcoach
cd speechcoach

# 2. Create virtual environment
python -m venv .venv
.venv\Scripts\activate  # Windows

# 3. Install dependencies
pip install -r requirements.txt

# 4. Verify CUDA
python -c "import torch; print(torch.cuda.is_available())"

# 5. Download Whisper model
python -c "from faster_whisper import WhisperModel; WhisperModel('base.en', device='cuda')"

# 6. Configure API keys
cp config/secrets.example.yaml config/secrets.yaml
# Edit secrets.yaml with Groq API key
```

### Pre-Production Validation
- [ ] Audio capture: 1-hour stress test with zero dropouts
- [ ] GPU inference: <100ms latency on target hardware
- [ ] End-to-end: <500ms feedback in real meeting scenario
- [ ] Failure modes: Graceful degradation for all error paths
- [ ] Memory leaks: Run overnight (8 hours), check memory growth
- [ ] User testing: 3 users complete 30-minute sessions

## Maintenance and Monitoring

### Metrics to Log (Per Session)
```python
{
    "session_id": "uuid",
    "duration_seconds": 3600,
    "utterances_processed": 450,
    "avg_transcription_latency_ms": 85,
    "p95_transcription_latency_ms": 120,
    "audio_dropouts": 0,
    "groq_api_calls": 30,
    "groq_api_failures": 2,
    "avg_wpm": 165,
    "coaching_triggers": 8,
    "gpu_vram_max_mb": 2400
}
```

### Alerting Thresholds
- **Critical**: Audio dropout rate >1%
- **Warning**: P95 latency >200ms
- **Warning**: VRAM usage >90%
- **Info**: Groq API failure rate >10%

## Future Enhancements (Post-Stage 6)

### Phase 2 Features
1. **Multi-language Support**: Download language-specific Whisper models
2. **Emotion Detection**: Integrate prosody analysis (pitch, energy)
3. **Historical Analytics**: Track WPM trends over weeks/months
4. **Cloud Sync**: Optional upload of sessions for review

### Phase 3 Features
1. **Real-time Diarization**: Identify multiple speakers in meeting
2. **Live Captioning**: Export to OBS for streaming
3. **Integration APIs**: Zoom/Teams plugins for automated feedback
4. **Mobile Companion**: iOS/Android app for remote monitoring

## References

- [faster-whisper Documentation](https://github.com/SYSTRAN/faster-whisper)
- [Silero VAD](https://github.com/snakers4/silero-vad)
- [Groq API](https://console.groq.com/docs)
- [PyQt6 Documentation](https://doc.qt.io/qtforpython-6/)
- [Windows WASAPI](https://docs.microsoft.com/en-us/windows/win32/coreaudio/wasapi)
