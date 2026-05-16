# 🎹 Dancing Keys — Research & Progress Log

> **Purpose**: Persistent record of all research, discoveries, decisions, and progress.  
> **If you're a new agent/session**: Read this file FIRST to understand where the project stands.

# Dancing Mouse — Research & Development Log

**Goal**: Build a Windows desktop app that synchronizes the **EvoFox Phantom RGB Gaming Mouse** lighting effects with music/audio in real time.

**Target Hardware**:
- EvoFox Phantom Gaming Mouse (18F8:1286)
- **Keyboards (Dell G15, Redragon K630)** have been **DROPPED** from the project due to firmware/hardware limitations preventing real-time USB lighting control.

**Preferred Language**: Python (3.14.3 installed on system)  
**Workspace**: `V:\PROJECTS\DANCING KEYS\`  
**OS**: Windows 11, machine name `DESKTOP-SOA4626`

---

## Project Status

| Phase | Status | Notes |
|-------|--------|-------|
| Phase 1: Device Discovery | ✅ COMPLETE | Keyboards ruled out. EvoFox Phantom identified and protocol verified. |
| Phase 2: Diagnostic Toolkit | 🟡 IN PROGRESS | Successfully changed mouse color via pywinusb without freezing input. Need to isolate exact byte payload. |
| Phase 3: Audio Engine | 🔲 NOT STARTED | Stack chosen (PyAudioWPatch + aubio). |
| Phase 4: Lighting Engine | 🔲 NOT STARTED | Pending USB reverse-engineering. |
| Phase 5: UI | 🔲 NOT STARTED | Future phase |

### CRITICAL UPDATE & HAND-OFF NOTES (2026-05-15, Session 2)
- **EvoFox Phantom Mouse (18F8:1286) is the SOLE TARGET**.
- The mouse **ACCEPTS** HID Feature Reports (Report ID `0x07`) over Interface 1.
- **MAJOR DISCOVERY**: Using `hidapi` grabs exclusive access to the mouse on Windows, which **freezes standard mouse movement and clicking**. 
- **SOLUTION**: We migrated to `pywinusb` (`pip install pywinusb`), which uses non-exclusive access. This allows us to send lighting commands without interrupting normal mouse usage!
- **HARDWARE LIMITATION**: The 4 available colors (Red, Purple, Blue, Pink) are physically hard-linked to the 4 DPI profile slots via the `0x09` command. We cannot change the actual color rapidly without violently jumping the user's cursor speed.
- **THE WORKAROUND (SUCCESS!)**: We captured the native "Lighting Effect" mode command (`0x13`). 
  - `[0x07, 0x13, 0x7f, 0x17, 0x0f, 0x00, 0x00, 0x00]` = **OFF**
  - `[0x07, 0x13, 0x7f, 0x13, 0x0f, 0x00, 0x00, 0x00]` = **ON (Fast Cycle)**
- **CONCLUSION**: By rapidly sending the OFF and ON commands, we can create a custom strobe/flash effect perfectly synced to the audio beat, all while completely preserving the user's cursor sensitivity and DPI! 
- **PROJECT STATUS**: 🟢 **UNBLOCKED**. We are moving to Phase 3: Building the Audio Engine.

---

### Phase 1 Research Findings (COMPLETED 2026-05-15)

### Device: EvoFox Phantom Gaming Mouse
**VERDICT: ✅ SUCCESS — Accepts HID Feature Reports!**

#### System Scan Results
- **VID**: `0x18F8`
- **PID**: `0x1286`
- **Chipset**: Likely Instant A704F / Maxxter
- **Software**: Installed locally at `C:\Program Files (x86)\EvoFox Phantom Gaming Mouse\`

#### Protocol Details
- **Communication method**: `hid_send_feature_report`
- **Report Length**: 16 bytes
- **Report ID**: `0x07`
- **Interface**: IF1 (`usage_page >= 0xFF00`)
- **Current Block**: The mouse acknowledges the packet, but visual changes do not trigger with generic A704F mode codes (like `0x16` for STATIC). USB packet sniffing is the mandatory next step.

---

### Other USB Devices on System (for reference)

| VID:PID | Description |
|---------|-------------|
| 258A:002A | **Redragon K630** (our target) |
| 18F8:1286 | Another USB keyboard (HID composite) |
| 0C45:6738 | Webcam (Microdia) |
| 2A7A:9597 | Unknown HID device |
| 1C4F:0002 | Another keyboard (SiGma Micro) |
| 275D:0BA6 | Mouse device |
| 045E:028E | Xbox controller (Microsoft) |
| 2563:0575 | Game controller |
| 038F:1200 | Bluetooth keyboard (SteelSeries) |

---

## Audio Engine — Chosen Stack

| Component | Library | Version | Status |
|-----------|---------|---------|--------|
| System audio capture | PyAudioWPatch | ≥0.2.13 | 🔲 Not installed |
| Mic capture | sounddevice | ≥0.5.0 | 🔲 Not installed |
| FFT / frequency analysis | NumPy | ≥1.26.0 | 🔲 Not installed |
| Signal processing | SciPy | ≥1.12.0 | 🔲 Not installed |
| Beat detection / BPM | aubio | ≥0.4.9 | 🔲 Not installed |
| HID communication | hidapi | ≥0.14.0 | 🔲 Not installed |
| OpenRGB client | openrgb-python | ≥0.3.0 | 🔲 Not installed |
| Windows audio control | pycaw | ≥20240210 | 🔲 Not installed |

### Latency Budget
- Audio capture: ~23ms (1024 samples @ 44.1kHz)
- FFT + beat detection: ~2ms
- HID command: ~5-15ms
- Keyboard response: ~10-50ms
- **Total target: 40-90ms** (under 100ms perceptual threshold)

---

## Architecture Decision: Module Structure

```
dancing-keys/
├── audio/          → capture, analysis, beat detection, metrics
├── devices/        → device interfaces (K630), HID, device manager
├── lighting/       → engine, brightness mapping, fader, smoother
├── effects/        → bass_pulse, beat_flash, breathing, thunder, etc.
├── diagnostics/    → HID enumerator, brightness tester, latency tester
├── config/         → settings, profiles, defaults
├── ui/             → (Phase 5) desktop interface
└── main.py         → entry point
```

---

## Effect Modes Designed

| Mode | K630 Support | Description |
|------|-------------|-------------|
| Bass Pulse | ✅ 5 levels | Brightness follows bass energy |
| Beat Flash | ✅ | Sharp flash on beats |
| Ambient Breathing | ✅ | Slow sine wave synced to BPM |
| Thunder Mode | ✅ | Burst on peaks, long decay |
| Lo-Fi Smooth | ✅ | Very gentle brightness changes |
| Aggressive EDM | ✅ | Rapid beat-matched strobing |
| Cinematic Fade | ✅ | Long musical phrase fades |
| Wave Rhythm | ✅ | Gradual tempo waves |

---

## Safety Constraints (NEVER VIOLATE)

1. ❌ Do NOT modify firmware on device
2. ❌ Do NOT spam hardware commands faster than safe rates
3. ✅ Always implement rate limiting on HID writes (max 60/sec)
4. ✅ Always implement a kill switch / emergency stop
5. ✅ Always test with read-only operations first

---

## Key Decisions Made

| Decision | Chosen | Rationale |
|----------|--------|-----------|
| Primary target keyboard | Redragon K630 | Much better hardware control |
| Audio library | PyAudioWPatch | Only reliable WASAPI loopback option |
| Beat detection | aubio | C-based, real-time optimized |
| K630 control method | OpenRGB first, then hidapi | Safety + reliability |
| Language | Python | Rapid prototyping, all libraries available |
| Threading model | 4-5 threads | Separate audio, analysis, lighting, device I/O |

---

## Files Created So Far

| File | Location | Purpose |
|------|----------|---------|
| `RESEARCH_LOG.md` | `V:\PROJECTS\DANCING KEYS\` | This file — persistent progress log |
| `phase1_investigation_report.md` | Artifacts directory | Detailed Phase 1 report |

---

## What To Do Next (For Any Agent Continuing This Work)

1. **Review `diagnostics/pywinusb_brute.py`**.
2. Work with the user to test each of the 6 payloads in that script individually (wait for user confirmation between each).
3. Identify the EXACT 8-byte payload structure that successfully changes the EvoFox mouse color.
4. Verify if rapid-fire commands (e.g., 20-30Hz) using `pywinusb` work smoothly for audio-reactive syncing.
5. Move on to Phase 3: Building the Audio Engine (PyAudioWPatch + aubio).

---

*Last updated: 2026-05-15T16:30:00+05:30*
*Phase: 2 In Progress*
