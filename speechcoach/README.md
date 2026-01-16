# SpeechCoach

Real-time GPU-accelerated speech feedback system for Windows.

## Overview

SpeechCoach is a Windows application that provides real-time speaking feedback using:
- **GPU-accelerated Whisper** for <100ms transcription latency
- **LLM analysis** (Groq API) for intelligent coaching
- **Dual-stream audio capture** (microphone + system loopback)
- **Real-time UI** with PyQt6

## Quick Start

### Prerequisites

- Windows 10/11 (64-bit)
- Python 3.10+
- NVIDIA GPU with CUDA 11.8+ and 8GB+ VRAM
- 8GB+ RAM (16GB recommended)

### Installation

```bash
# 1. Clone repository
git clone <repo-url>
cd speechcoach

# 2. Create virtual environment
python -m venv .venv
.venv\Scripts\activate

# 3. Install PyTorch with CUDA (adjust for your CUDA version)
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# 4. Install dependencies
pip install -r requirements.txt

# 5. Verify CUDA
python -c "import torch; print(f'CUDA available: {torch.cuda.is_available()}')"

# 6. Create config files
mkdir config
cp config/config.example.yaml config/config.yaml
cp config/secrets.example.yaml config/secrets.yaml

# 7. Edit config/secrets.yaml and add your Groq API key
```

### Running

```bash
# Stage 1: Audio capture test (start here)
python stage1_test.py

# Stage 2: GPU Whisper benchmark
python stage2_benchmark.py

# Stage 3: Full pipeline (no UI)
python main.py

# Stage 4+: Full application with UI
python main.py --ui
```

## Project Structure

```
speechcoach/
├── docs/
│   ├── ARCHITECTURE.md          # System architecture and design
│   └── IMPLEMENTATION_GUIDE.md  # Step-by-step implementation
├── src/
│   ├── config.py                # Configuration management
│   ├── utils.py                 # Utility functions
│   ├── audio.py                 # Audio capture (Stage 1)
│   ├── vad.py                   # Voice Activity Detection (Stage 2)
│   ├── engine.py                # Whisper transcription (Stage 2)
│   ├── coaching.py              # LLM coaching (Stage 5)
│   ├── audio_process.py         # Audio capture process (Stage 3)
│   ├── engine_process.py        # Transcription process (Stage 3)
│   └── ui.py                    # PyQt6 UI (Stage 4)
├── config/
│   ├── config.yaml              # Main configuration
│   └── secrets.yaml             # API keys (gitignored)
├── tests/                       # Unit tests
├── stage1_test.py               # Stage 1 validation script
├── stage2_benchmark.py          # Stage 2 benchmark script
├── main.py                      # Main application
├── requirements.txt             # Python dependencies
└── README.md                    # This file
```

## Staged Implementation

SpeechCoach is designed to be built incrementally across 6 stages:

### ✅ Stage 1: Audio Capture Validation (2-3 hours)
- Dual-stream capture (mic + loopback)
- Live audio level display
- 5-minute stress test
- **Goal**: Zero audio dropouts

### ⬜ Stage 2: GPU Whisper Integration (3-4 hours)
- faster-whisper on CUDA
- Benchmark inference time
- Silero VAD integration
- **Goal**: <100ms transcription latency

### ⬜ Stage 3: Multiprocess Pipeline (4-6 hours)
- Process A: Audio capture → Queue
- Process B: Dequeue → Transcribe
- Graceful shutdown handling
- **Goal**: Robust pipeline without UI

### ⬜ Stage 4: Basic PyQt6 UI (4-5 hours)
- Live transcript display
- WPM gauge
- Speaker labels
- **Goal**: Real-time visualization

### ⬜ Stage 5: LLM Coaching (5-6 hours)
- Groq API integration
- 15-second sliding window
- Toast notifications
- **Goal**: Intelligent feedback

### ⬜ Stage 6: Polish (6-8 hours)
- Settings panel
- Transcript logging
- GPU monitoring
- Device hot-swap handling
- **Goal**: Production-ready

See [docs/IMPLEMENTATION_GUIDE.md](docs/IMPLEMENTATION_GUIDE.md) for detailed instructions.

## Configuration

### Main Config (`config/config.yaml`)

```yaml
audio:
  sample_rate: 16000
  buffer_seconds: 1.0
  vad_threshold: 0.5

model:
  model_name: "base.en"
  device: "cuda"
  compute_type: "float16"

coaching:
  enabled: true
  wpm_threshold: 180
  window_duration_seconds: 15

ui:
  window_width: 800
  window_height: 600
  max_transcript_utterances: 50
```

### Secrets (`config/secrets.yaml`)

```yaml
groq_api_key: "your-api-key-here"
```

## Performance Targets

| Metric | Target | How to Measure |
|--------|--------|----------------|
| Transcription Latency | <100ms per second of audio | Stage 2 benchmark |
| End-to-End Feedback | <500ms | Timestamp diff |
| Audio Dropout Rate | 0% | Stage 1 stress test |
| UI Frame Rate | 60 FPS | Stage 4 testing |
| GPU Memory | <3GB VRAM | nvidia-smi |

## Troubleshooting

### CUDA not detected
```bash
# Check NVIDIA driver
nvidia-smi

# Reinstall PyTorch with correct CUDA version
pip uninstall torch torchvision torchaudio
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

### Audio device not found
- Install VB-CABLE for loopback: https://vb-audio.com/Cable/
- Or enable "Stereo Mix" in Windows Sound settings

### High latency (>100ms)
1. Try int8 quantization: `compute_type: "int8"` in config
2. Switch to distil-whisper: `model_name: "distil-medium.en"`
3. Upgrade GPU (RTX 3060+ recommended)

### Queue backpressure warnings
- Normal if speaking very fast
- If persistent, increase `queue_max_size` in config
- Or reduce `buffer_seconds` to process smaller chunks

## Development

### Running Tests
```bash
pytest tests/
```

### Type Checking
```bash
mypy src/
```

### Linting
```bash
ruff check src/
black src/
```

### Building Executable
```bash
pyinstaller --onefile --windowed main.py
```

## Documentation

- [ARCHITECTURE.md](docs/ARCHITECTURE.md) - System design and architecture
- [IMPLEMENTATION_GUIDE.md](docs/IMPLEMENTATION_GUIDE.md) - Step-by-step build guide

## License

MIT License - See LICENSE file for details

## Contributing

Contributions welcome! Please:
1. Follow the staged implementation approach
2. Add tests for new features
3. Update documentation
4. Run linters before submitting PR

## Support

For issues and questions:
- GitHub Issues: <repo-url>/issues
- Documentation: See `docs/` directory

## Roadmap

### Phase 1 (Current)
- Stages 1-6 implementation
- Windows support
- English language only

### Phase 2 (Future)
- Multi-language support
- Emotion detection (prosody analysis)
- Historical analytics dashboard
- Export to PDF/DOCX

### Phase 3 (Future)
- Real-time diarization (multiple speakers)
- Zoom/Teams integration
- Mobile companion app
- Cloud sync

---

**Built with**: Python, PyTorch, faster-whisper, PyQt6, Groq API
