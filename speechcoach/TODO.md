# SpeechCoach - Implementation TODO

## Foundation (Complete)
- [x] Architecture design (docs/ARCHITECTURE.md)
- [x] Implementation guide (docs/IMPLEMENTATION_GUIDE.md)
- [x] Configuration system (src/config.py)
- [x] Utility functions (src/utils.py)
- [x] Requirements specification (requirements.txt)
- [x] Documentation (README.md, PROJECT_SUMMARY.md)
- [x] Config templates (config/config.example.yaml, secrets.example.yaml)
- [x] .gitignore

---

## STAGE 1: Audio Capture Validation (Est: 2-3 hours)

### Setup
- [ ] Create virtual environment
- [ ] Install dependencies from requirements.txt
- [ ] Install VB-CABLE or enable Stereo Mix

### Implementation
- [ ] Create `src/audio.py` with DualStreamCapture class
- [ ] Implement device enumeration
- [ ] Implement dual-stream capture (mic + loopback)
- [ ] Add dB level calculation
- [ ] Create `stage1_test.py` for live level display
- [ ] Add test clip saving functionality

### Testing
- [ ] Run device enumeration test
- [ ] Verify live dB levels update smoothly
- [ ] Save 10-second test clip
- [ ] Playback test clip (verify quality)
- [ ] Run 5-minute stress test
- [ ] Verify zero audio dropouts

### Completion Criteria
- [ ] Device enumeration works
- [ ] Live dB levels display at 10 Hz
- [ ] Test clips save and playback cleanly
- [ ] 5-minute stress test: 0 dropouts
- [ ] No clipping (dB never exceeds 0)

---

## STAGE 2: GPU Whisper Integration (Est: 3-4 hours)

### Setup
- [ ] Verify CUDA installation (nvidia-smi)
- [ ] Install PyTorch with CUDA support
- [ ] Test CUDA availability in Python

### Implementation
- [ ] Create `src/engine.py` with TranscriptionEngine class
- [ ] Implement faster-whisper loading
- [ ] Create `src/vad.py` with Silero VAD wrapper
- [ ] Create `stage2_benchmark.py` for performance testing
- [ ] Implement GPU memory monitoring

### Testing
- [ ] Verify CUDA detection works
- [ ] Load base.en model successfully
- [ ] Benchmark on Stage 1 test clips
- [ ] Test Silero VAD accuracy
- [ ] Monitor VRAM usage during inference

### Decision Point
- [ ] Measure average latency (ms per second of audio)
- [ ] If <80ms: Keep base.en ✅
- [ ] If 80-100ms: Keep base.en (acceptable) ✅
- [ ] If 100-150ms: Try int8 quantization
- [ ] If >150ms: Switch to distil-whisper or tiny.en

### Completion Criteria
- [ ] CUDA detected and working
- [ ] Model loads successfully
- [ ] Average latency <100ms/sec
- [ ] VRAM usage <3GB
- [ ] VAD detects speech accurately

---

## STAGE 3: Multiprocess Pipeline (Est: 4-6 hours)

### Implementation
- [ ] Create `src/audio_process.py` (Process A)
- [ ] Create `src/engine_process.py` (Process B)
- [ ] Create `main.py` for process orchestration
- [ ] Implement Queue for audio chunks
- [ ] Implement Pipe for transcription results
- [ ] Add signal handlers for graceful shutdown

### Testing
- [ ] Both processes start successfully
- [ ] Audio flows through queue
- [ ] Transcriptions appear in console
- [ ] WPM calculated correctly
- [ ] Test queue backpressure (slow down Process B)
- [ ] Test Ctrl+C shutdown (completes in <2 sec)
- [ ] Test mic disconnect recovery
- [ ] Test Process B crash recovery
- [ ] Run 30-minute continuous test

### Completion Criteria
- [ ] Clean process startup/shutdown
- [ ] No inter-process communication errors
- [ ] Graceful shutdown within 2 seconds
- [ ] All failure modes handled
- [ ] 30-minute run with zero crashes

---

## STAGE 4: Basic PyQt6 UI (Est: 4-5 hours)

### Implementation
- [ ] Create `src/ui.py` with SpeechCoachUI class
- [ ] Implement transcript ScrollArea
- [ ] Add WPM gauge (QProgressBar)
- [ ] Add speaker color coding
- [ ] Implement auto-scroll
- [ ] Add QTimer for pipe polling (60 FPS)
- [ ] Integrate UI into main.py

### Testing
- [ ] UI window opens correctly
- [ ] Transcripts appear in real-time
- [ ] Blue text for user, gray for system
- [ ] WPM gauge updates smoothly
- [ ] Auto-scroll works
- [ ] UI responsive at 200+ WPM
- [ ] No frame drops during fast speech

### Completion Criteria
- [ ] UI renders at 60 FPS
- [ ] Transcript displays last 50 utterances
- [ ] WPM gauge accurate
- [ ] No UI lag or freezing

---

## STAGE 5: LLM Coaching Integration (Est: 5-6 hours)

### Setup
- [ ] Get Groq API key (https://console.groq.com/)
- [ ] Add API key to config/secrets.yaml

### Implementation
- [ ] Create `src/coaching.py` with CoachingEngine class
- [ ] Implement Groq API client
- [ ] Add transcript window accumulation (15 seconds)
- [ ] Implement async LLM calls (don't block transcription)
- [ ] Add filler word detection
- [ ] Create coaching prompt
- [ ] Implement local heuristics fallback
- [ ] Add toast notification to UI
- [ ] Add fade animation

### Testing
- [ ] Groq API client initializes
- [ ] 15-second windows accumulate correctly
- [ ] LLM analysis returns valid JSON
- [ ] Toast appears with advice
- [ ] Toast fades after 3 seconds
- [ ] Transcription continues during API calls
- [ ] Fallback works when API fails

### Completion Criteria
- [ ] Coaching advice appears within 2 seconds
- [ ] No blocking of transcription pipeline
- [ ] Graceful degradation on API failure
- [ ] Relevant and helpful advice

---

## STAGE 6: Polish & Edge Cases (Est: 6-8 hours)

### Features
- [ ] Create settings dialog
- [ ] Implement QSettings persistence
- [ ] Add transcript logging to file
- [ ] Add rotating log handler
- [ ] Implement GPU monitoring (every 60s)
- [ ] Add VRAM warning threshold
- [ ] Handle audio device hot-swap
- [ ] Add error recovery for all edge cases

### Testing
- [ ] Settings save/load correctly
- [ ] Transcript logs rotate at 10 MB
- [ ] GPU monitoring doesn't impact performance
- [ ] Device hot-swap doesn't crash
- [ ] 1-hour real-world session test
- [ ] All error paths tested

### User Testing
- [ ] 3 users complete 30-minute sessions
- [ ] Collect feedback
- [ ] Fix critical issues
- [ ] Verify coaching advice relevance

### Completion Criteria
- [ ] All settings persist across sessions
- [ ] Logs rotate properly
- [ ] No crashes during 1-hour session
- [ ] Graceful handling of all errors
- [ ] User testing successful

---

## Production Deployment

### Documentation
- [ ] Finalize README.md
- [ ] Update ARCHITECTURE.md with any changes
- [ ] Create user guide
- [ ] Document known limitations

### Build
- [ ] Create PyInstaller spec file
- [ ] Build standalone executable
- [ ] Test on clean Windows install
- [ ] Create installer (optional)

### Release Checklist
- [ ] All stages complete
- [ ] All tests passing
- [ ] User testing successful
- [ ] Documentation complete
- [ ] Known issues documented
- [ ] Performance targets met

---

## Future Enhancements (Post-MVP)

### Phase 2
- [ ] Multi-language support
- [ ] Emotion detection (prosody analysis)
- [ ] Historical analytics dashboard
- [ ] Export to PDF/DOCX
- [ ] Settings import/export

### Phase 3
- [ ] Real-time speaker diarization
- [ ] Zoom/Teams integration
- [ ] Mobile companion app
- [ ] Cloud sync
- [ ] Team analytics

---

## Notes

### Current Stage: Foundation Complete
**Next**: Start Stage 1 - Audio Capture Validation

### Time Estimates
- Foundation: ✅ Complete
- Stage 1-6: ~30 hours total
- Testing & Polish: +10 hours
- **Total to Production**: ~40 hours

### Success Metrics
- Transcription latency: <100ms
- End-to-end feedback: <500ms
- Audio dropout rate: 0%
- UI frame rate: 60 FPS
- VRAM usage: <3GB

---

**Last Updated**: 2026-01-16
**Status**: Ready to begin Stage 1
