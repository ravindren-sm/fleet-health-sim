# SpeechCoach - Project Summary

## What Is This?

SpeechCoach is a **real-time speech feedback system** for Windows that uses GPU-accelerated Whisper transcription and LLM analysis to help users improve their speaking skills during presentations, meetings, or practice sessions.

## Key Features

- **<100ms transcription latency** using faster-whisper on CUDA
- **Dual-stream audio capture** (microphone + system loopback)
- **Real-time WPM (words per minute) tracking** with rolling averages
- **Intelligent coaching** via LLM analysis (Groq API)
- **Live PyQt6 UI** with transcript display and visual feedback
- **Production-ready architecture** with multiprocess pipeline

## Architecture Overview

### Three-Process Design

```
[Process A: Audio Capture]
    ↓ (Queue)
[Process B: Transcription Engine]
    ↓ (Pipe)
[Process C: PyQt6 UI]
```

**Why multiprocess?**
- Process A runs at high priority for zero audio dropouts
- Process B can block on GPU without affecting audio
- Process C renders UI at 60 FPS independently
- Windows multiprocessing spawn mode requires this design for CUDA

### Data Flow

1. **Audio Capture** (Process A)
   - Captures mic + loopback at 16kHz mono
   - Silero VAD gates out silence
   - Pushes 1-second chunks to Queue

2. **Transcription** (Process B)
   - Dequeues audio chunks
   - faster-whisper transcribes on GPU (~80ms)
   - Calculates WPM from text
   - Every 15 seconds: LLM analyzes speech quality
   - Sends results via Pipe to UI

3. **UI Display** (Process C)
   - Receives transcript updates
   - Renders live transcript (last 50 utterances)
   - Updates WPM gauge
   - Shows coaching toast notifications

## Staged Implementation

The project is designed to be built **incrementally** across 6 stages:

| Stage | Duration | Deliverable |
|-------|----------|-------------|
| 1 | 2-3 hours | Audio capture validation (zero dropouts) |
| 2 | 3-4 hours | GPU Whisper benchmark (<100ms latency) |
| 3 | 4-6 hours | Multiprocess pipeline (no UI) |
| 4 | 4-5 hours | Basic PyQt6 UI |
| 5 | 5-6 hours | LLM coaching integration |
| 6 | 6-8 hours | Polish and edge cases |

**Total**: ~30 hours from zero to production

## Tech Stack

| Component | Technology | Why? |
|-----------|-----------|------|
| Transcription | faster-whisper | 4x faster than openai-whisper, CUDA support |
| Audio Capture | soundcard | Native WASAPI loopback on Windows |
| VAD | Silero VAD | 90% reduction in false triggers vs volume threshold |
| LLM | Groq API | <250ms latency, free tier 14K req/day |
| UI | PyQt6 | Native performance, 60 FPS rendering |
| Config | YAML + dataclasses | Type-safe, easy to edit |

## Critical Implementation Rules

### 1. Windows Multiprocessing
```python
# REQUIRED: Set spawn method explicitly
if __name__ == "__main__":
    multiprocessing.set_start_method('spawn')
```

### 2. CUDA Import Location
```python
# WRONG: Import at top level
from faster_whisper import WhisperModel

# RIGHT: Import inside process function
def transcription_process():
    from faster_whisper import WhisperModel
    model = WhisperModel(...)
```

**Why?** Windows spawn mode creates new Python interpreter. CUDA objects can't serialize across process boundary.

### 3. Queue Backpressure
```python
# Don't block audio thread
try:
    queue.put(chunk, timeout=0.1)
except queue.Full:
    dropped_chunks += 1  # Log and continue
```

### 4. Graceful Shutdown
```python
# Use timeouts on join
process.join(timeout=2.0)
if process.is_alive():
    process.terminate()
```

## Performance Targets

| Metric | Target | Measurement |
|--------|--------|-------------|
| Transcription | <100ms/sec | Stage 2 benchmark |
| End-to-end | <500ms | Timestamp diff |
| Audio dropouts | 0% | Stage 1 stress test |
| UI frame rate | 60 FPS | QTimer interval |
| VRAM usage | <3GB | nvidia-smi |

## File Structure

```
speechcoach/
├── docs/
│   ├── ARCHITECTURE.md          # Detailed system design
│   └── IMPLEMENTATION_GUIDE.md  # Step-by-step build guide
├── src/
│   ├── config.py                # Configuration (done)
│   ├── utils.py                 # Utilities (done)
│   ├── audio.py                 # Stage 1
│   ├── vad.py                   # Stage 2
│   ├── engine.py                # Stage 2
│   ├── audio_process.py         # Stage 3
│   ├── engine_process.py        # Stage 3
│   ├── coaching.py              # Stage 5
│   └── ui.py                    # Stage 4
├── config/
│   ├── config.example.yaml      # Template (done)
│   └── secrets.example.yaml     # Template (done)
├── tests/                       # Unit tests (Stage 6)
├── main.py                      # Main orchestration (Stage 3)
├── requirements.txt             # Dependencies (done)
└── README.md                    # User documentation (done)
```

## Current Status

### ✅ Completed
- [x] Architecture design
- [x] Configuration system (`src/config.py`)
- [x] Utility functions (`src/utils.py`)
- [x] Requirements specification
- [x] Documentation (ARCHITECTURE.md, IMPLEMENTATION_GUIDE.md)
- [x] Config templates

### ⬜ TODO
- [ ] Stage 1: Audio capture implementation
- [ ] Stage 2: GPU Whisper integration
- [ ] Stage 3: Multiprocess pipeline
- [ ] Stage 4: PyQt6 UI
- [ ] Stage 5: LLM coaching
- [ ] Stage 6: Polish and testing

## Next Steps

### Immediate (Start Here)
1. Set up Python environment
2. Install dependencies (`requirements.txt`)
3. Verify CUDA installation
4. Implement Stage 1 (audio capture)

### Follow Implementation Guide
See `docs/IMPLEMENTATION_GUIDE.md` for detailed step-by-step instructions for each stage.

## Key Design Decisions

### Why faster-whisper instead of openai-whisper?
- **4x faster** inference via CTranslate2 optimizations
- **50% less VRAM** with float16 quantization
- Same accuracy as openai-whisper
- Better suited for real-time applications

### Why multiprocess instead of multithreading?
- **Python GIL** would serialize audio capture and GPU work
- **Windows CUDA** requires spawn mode (no shared memory)
- **Clean separation** of concerns (audio, GPU, UI)
- **Fault isolation** (GPU crash doesn't kill audio)

### Why Groq API instead of local LLM?
- **<250ms latency** (vs 2-5 seconds for local LLM)
- **Free tier** sufficient for most users (14K req/day)
- **No local GPU memory** consumed
- **Fallback** to local heuristics if API unavailable

### Why soundcard instead of pyaudio?
- **Native WASAPI** support on Windows
- **Lower latency** (direct WASAPI access)
- **Simpler API** for loopback capture
- **Active maintenance** (pyaudio is deprecated)

## Hardware Requirements

### Minimum
- Windows 10/11
- Intel i5 (4 cores)
- NVIDIA GTX 1060 (6GB VRAM)
- 8GB RAM

### Recommended
- Windows 11
- Intel i7 (8 cores)
- NVIDIA RTX 3060 (12GB VRAM)
- 16GB RAM

### For <100ms Latency
- **RTX 3060** or better
- **base.en** model with **float16** compute type
- **CUDA 11.8+**

## Common Issues

### "CUDA not available"
```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

### "Audio device not found"
- Install VB-CABLE: https://vb-audio.com/Cable/
- Or enable Stereo Mix in Sound settings

### "Latency >100ms"
1. Try `compute_type: "int8"`
2. Switch to `model_name: "tiny.en"`
3. Upgrade GPU

### "Queue full warnings"
- Normal during fast speech
- Increase `queue_max_size` in config
- Or reduce `buffer_seconds`

## Development Workflow

```bash
# 1. Activate environment
.venv\Scripts\activate

# 2. Make changes to src/

# 3. Run tests
pytest tests/

# 4. Check types
mypy src/

# 5. Lint
ruff check src/

# 6. Format
black src/

# 7. Run application
python main.py
```

## Testing Strategy

### Unit Tests (pytest)
- Test each module in isolation
- Mock GPU/audio devices
- Fast (<1 second per test)

### Integration Tests
- Stage 1: 5-minute audio capture stress test
- Stage 2: GPU benchmark on test clips
- Stage 3: 30-minute pipeline run
- Stage 5: Mock Groq API responses

### User Acceptance Testing
- 3 users, 30-minute sessions
- Real meeting scenarios
- Verify coaching advice relevance

## Documentation

### For Developers
- **ARCHITECTURE.md**: System design, data flow, protocols
- **IMPLEMENTATION_GUIDE.md**: Step-by-step build instructions
- **PROJECT_SUMMARY.md**: This file (quick reference)

### For Users
- **README.md**: Installation, usage, troubleshooting
- **Config files**: Inline comments explain all settings

## License

MIT License - See LICENSE file for details

## Contact

For questions about the architecture or implementation:
- Read IMPLEMENTATION_GUIDE.md first
- Check existing issues
- Open new issue with [Architecture] tag

---

**Last Updated**: 2026-01-16
**Status**: Foundation Complete, Ready for Stage 1 Implementation
