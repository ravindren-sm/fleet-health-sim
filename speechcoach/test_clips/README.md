# Test Audio Clips

This directory contains test audio clips generated during Stage 1 validation.

## Files

Test clips are automatically named with timestamps:
- `mic_test_YYYYMMDD_HHMMSS.wav` - Microphone test recordings
- `loopback_test_YYYYMMDD_HHMMSS.wav` - System audio loopback recordings

## Format

All test clips are:
- **Format**: WAV (PCM)
- **Sample Rate**: 16,000 Hz (16 kHz)
- **Channels**: 1 (Mono)
- **Bit Depth**: 16-bit
- **Duration**: 10 seconds (default)

## Quality Verification

To verify audio quality:

1. **Play the clips** in your media player (Windows Media Player, VLC, etc.)
2. **Listen for**:
   - Clear audio (no distortion or clipping)
   - Consistent volume throughout
   - No dropouts or gaps
   - No excessive noise or hiss

3. **Check waveforms** (optional):
   - Open in Audacity or similar audio editor
   - Verify waveform is consistent
   - Check for clipping (waveform hitting top/bottom)

## Expected Results

### Microphone Clips
- Should contain your voice clearly
- Background noise should be minimal
- No clipping unless you spoke very loudly

### Loopback Clips
- Should contain whatever audio was playing on your system
- Quality should match the original audio source
- No dropouts or synchronization issues

## Troubleshooting

### No Audio in Microphone Clip
- Check microphone is selected and unmuted in Windows Sound settings
- Verify microphone works in other applications
- Check levels during recording (`stage1_test.py` shows live levels)

### No Audio in Loopback Clip
- Install VB-CABLE: https://vb-audio.com/Cable/
- Or enable "Stereo Mix" in Windows Sound settings
- Ensure audio was playing during recording

### Distorted Audio
- Reduce input gain in Windows Sound settings
- Speak/play audio at lower volume during recording
- Check for levels >0 dB during capture (indicates clipping)

### Choppy Audio / Dropouts
- Close other audio applications
- Reduce system load (close unnecessary programs)
- Run `stage1_stress_test.py` to validate capture stability
- Consider increasing buffer size in configuration

## Cleanup

These test files are for validation only and can be deleted after verifying quality:

```bash
# Windows
del /Q *.wav

# Unix/Linux
rm -f *.wav
```

## Next Steps

After verifying test clip quality:
1. ✓ Clips play back cleanly
2. ✓ No distortion or dropouts
3. → Proceed to Stage 2: GPU Whisper Integration

---

**Note**: This directory is gitignored. Test clips will not be committed to the repository.
