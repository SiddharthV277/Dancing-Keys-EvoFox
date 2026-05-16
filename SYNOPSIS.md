# Dancing Keys — Project Synopsis

> **Real-time audio-reactive RGB strobe controller for the EvoFox Phantom Gaming Mouse, built entirely from reverse-engineered HID protocols.**

---

## Overview

**Dancing Keys** is a desktop application that captures system audio in real-time, detects musical beats using spectral flux onset detection, and strobes the RGB lighting of an EvoFox Phantom gaming mouse in perfect sync with the music. The project involved reverse-engineering a proprietary USB HID protocol from scratch, building a low-latency audio analysis pipeline, and packaging everything into a polished desktop app with a React + Tailwind CSS frontend.

**Tech Stack:** Python · React · Tailwind CSS · WebSocket · NumPy · PyAudio (WASAPI) · USB HID · PyInstaller

---

## The Problem

Consumer gaming peripherals like the EvoFox Phantom mouse ship with basic vendor software that offers static lighting presets — breathing, color cycling, solid colors. There is:

- **No API** for third-party control
- **No SDK** or documentation of the USB protocol
- **No way** to sync lighting with music or any external input

The goal was to make this $15 mouse do something its manufacturer never intended: **flash its RGB LED in perfect sync with any song playing on the system**.

---

## The Journey

### Phase 1: Research & Reconnaissance

**Objective:** Understand how the mouse communicates with the PC.

1. **USB Descriptor Analysis** — Used Windows Device Manager and `pywinusb` to enumerate the mouse's HID interfaces. Discovered the device exposes multiple HID interfaces; Interface 0 handles standard mouse input (movement, clicks), while **Interface 1** handles vendor-specific feature reports.

2. **Traffic Capture** — Installed **Wireshark + USBPcap** and captured USB traffic while toggling lighting modes in the vendor software. This revealed the exact byte sequences the software sends to change colors.

3. **Protocol Mapping** — Through systematic analysis of captured packets, mapped out the 8-byte HID feature report structure:
   ```
   [Report ID] [Command] [Param1] [Param2] [Param3] [0x00] [0x00] [0x00]
   ```
   Key discoveries:
   - **Report ID:** Always `0x07`
   - **Lighting ON:** `07 13 7F 13 0F 00 00 00`
   - **Lighting OFF:** `07 13 7F 17 0F 00 00 00`
   - **DPI/Color profiles:** `07 09 XX YY ZZ 00 00 00` (changes both DPI sensitivity AND LED color simultaneously — a critical hardware constraint)

### Phase 2: First Contact

**Objective:** Send commands to the mouse programmatically.

1. **Initial Attempt (hidapi)** — Failed. The `hidapi` library opens devices in exclusive mode, which blocks the mouse cursor from moving. Unusable for a peripheral that needs to remain functional.

2. **Solution (pywinusb)** — Switched to `pywinusb.hid`, which uses **non-exclusive access** via Windows HID API. This allows sending feature reports to Interface 1 without interrupting the cursor on Interface 0.

3. **First Success** — Successfully turned the mouse LED red, then blue, then off — all from Python. The mouse continued working normally as a pointing device throughout.

### Phase 3: Audio Capture Pipeline

**Objective:** Capture and analyze system audio (not microphone) in real-time.

1. **WASAPI Loopback** — Used `PyAudioWPatch` (a fork of PyAudio with Windows WASAPI support) to capture the system's audio output as a loopback stream. This captures whatever is playing through the speakers — Spotify, YouTube, games — without needing a microphone.

2. **Stream Configuration:**
   - Format: 16-bit PCM
   - Sample Rate: 48,000 Hz (device native)
   - Buffer Size: 512 samples (~10.7ms latency)
   - Channels: Matched to output device (typically stereo)

### Phase 4: Beat Detection — The Core Challenge

**Objective:** Detect musical beats in real-time with minimal latency.

#### Attempt 1: Bass Energy Thresholding
- Computed FFT, summed bass frequency bins (90–470 Hz), compared against rolling average
- **Problem:** Too many false positives on sustained bass notes; missed snare hits and hi-hats

#### Attempt 2: Genre-Aware Adaptive Thresholds
- Added spectral centroid analysis and beat density tracking
- Classified music into genres (EDM, Hip-Hop, Rock, Chill) and auto-tuned thresholds per genre
- **Problem:** Overengineered. Four tunable parameters, complex classification logic, but the strobe effect is fundamentally just ON/OFF

#### Attempt 3: Spectral Flux Onset Detection (Final)
- Implemented the same algorithm used by **aubio** (the industry-standard real-time audio analysis library), but in pure NumPy since aubio requires C++ build tools
- **How it works:**
  1. Compute windowed FFT of each 512-sample chunk
  2. Calculate **spectral flux** = sum of positive magnitude changes between consecutive frames
  3. Maintain a rolling window of flux values (50 frames)
  4. **Adaptive threshold** = `median(flux_history) + 1.3 × stddev(flux_history)`
  5. If current flux exceeds threshold AND a minimum cooldown (55ms) has elapsed → **onset detected**
- **Result:** Clean, accurate beat detection with zero user-configurable parameters. The algorithm self-tunes to any music style.

**Final strobe logic (4 lines):**
```python
if is_onset:
    mouse.off()           # Flash! LED goes dark
    last_onset = now
elif now - last_onset > 0.08:
    mouse.on()            # LED comes back on after 80ms hold
```

### Phase 5: The DPI Trap

**Critical Discovery:** The EvoFox Phantom's LED colors are physically tied to DPI sensitivity profiles. Sending a "change to red" command (`0x09`) also changes the mouse's DPI to 800. This means:

- Any multi-color mode **ruins the user's cursor sensitivity**
- The DPI buttons on the mouse can get confused about which profile is active

**Solution:** Abandoned multi-color mode entirely. The strobe effect uses only `ON/OFF` commands (`0x13`/`0x17`), which control the lighting effect state **without touching DPI**. This preserves the user's chosen sensitivity and keeps the physical DPI buttons functional.

**Mouse Reset:** On app close, the system sends a DPI-1 (Blue) reset command followed by lighting ON, then releases the HID device — ensuring the mouse returns to its factory default state.

### Phase 6: The UI

**Objective:** Build a visually stunning, minimal interface.

1. **First attempt (customtkinter)** — Functional but ugly. Tkinter's canvas limitations made the pulsing orb look basic.

2. **Final implementation (React + Tailwind CSS):**
   - **Circular ribbon spectrum visualizer** — 6 overlapping wave layers driven by real FFT frequency data mapped around a ring, inspired by professional audio visualization. Red/coral and cyan/blue ribbons flow organically with the music.
   - **64-bin log-scaled FFT** streamed at ~30fps from Python backend via WebSocket
   - High-DPI canvas rendering with device pixel ratio scaling
   - Minimal controls: single START/STOP button, startup toggle, minimize to tray

### Phase 7: Packaging

- **PyInstaller** bundles the Python backend + built React frontend into a single 27 MB `.exe`
- **System tray** support via `pystray` — the app can minimize to tray and continue strobing silently
- **Windows startup** registration via `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` registry key
- **Headless mode (`--startup` flag):** When launched at boot, the app skips the browser, auto-starts the audio engine, and runs silently in the system tray. The user can right-click the tray icon to open the visualizer UI or quit.

---

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                    DancingKeys.exe                   │
│                                                     │
│  ┌──────────────┐    WebSocket     ┌──────────────┐ │
│  │  Python       │◄───(8765)──────►│  React UI    │ │
│  │  Backend      │    30fps state  │  (Tailwind)  │ │
│  │               │    + 64 FFT bins│              │ │
│  │  ┌──────────┐ │                 │  ┌─────────┐ │ │
│  │  │  Audio   │ │    HTTP (5173)  │  │ Canvas  │ │ │
│  │  │  Engine  │ │───serves build──│  │ Ribbon  │ │ │
│  │  │  (WASAPI)│ │                 │  │ Spectrum│ │ │
│  │  └────┬─────┘ │                 │  └─────────┘ │ │
│  │       │       │                 └──────────────┘ │
│  │  ┌────▼─────┐ │                                  │
│  │  │  Onset   │ │    ┌──────────────┐              │
│  │  │  Detect  │ │    │  System Tray │              │
│  │  │ (SpecFlux)│ │    │  (pystray)   │              │
│  │  └────┬─────┘ │    └──────────────┘              │
│  │       │       │                                  │
│  │  ┌────▼─────┐ │    ┌──────────────┐              │
│  │  │  Mouse   │ │    │  Startup Reg │              │
│  │  │  HID     │─┼───►│  (winreg)    │              │
│  │  │  Control │ │    └──────────────┘              │
│  │  └──────────┘ │                                  │
│  └──────────────┘                                   │
└─────────────────────────────────────────────────────┘
```

---

## Technical Highlights

| Aspect | Detail |
|--------|--------|
| **Latency** | ~10ms audio capture + ~5ms FFT + ~1ms HID write = **<20ms** total |
| **Beat Detection** | Spectral flux onset detection with adaptive median+stddev threshold |
| **Parameters** | **Zero** user-configurable knobs — fully self-tuning |
| **HID Protocol** | Reverse-engineered 8-byte vendor feature reports (Report ID 0x07) |
| **Audio Source** | WASAPI loopback — captures any system audio without a microphone |
| **Visualization** | 64-bin log-FFT → 6-layer circular ribbon spectrum (Canvas 2D) |
| **Packaging** | Single 27 MB EXE via PyInstaller (Python + React + all deps) |

---

## Key Learnings

1. **Reverse engineering USB protocols** is methodical: capture traffic → identify patterns → test hypotheses → document. Wireshark + USBPcap is the essential toolkit.

2. **HID exclusive vs. non-exclusive access** matters enormously. The wrong library choice (`hidapi`) would have made the mouse unusable during control.

3. **Audio-reactive systems** need careful latency budgeting. Every millisecond between sound reaching the speakers and the LED flashing is perceptible. The 512-sample buffer at 48kHz gives ~10ms latency — fast enough for human perception.

4. **Simpler beats complex.** The final beat detection algorithm (spectral flux) is both simpler AND more accurate than the multi-parameter genre-detection system it replaced. The adaptive threshold handles every genre automatically.

5. **Hardware constraints shape software design.** The DPI-linked color profiles forced abandoning multi-color mode entirely — but the resulting strobe-only design is cleaner and more reliable.

---

## File Structure

```
DANCING KEYS/
├── app.py              # Python backend (audio + HID + WebSocket server)
├── reset_mouse.py      # Utility: reset mouse to factory defaults
├── DancingKeys.spec    # PyInstaller build configuration
├── RESEARCH_LOG.md     # Raw research notes from protocol analysis
├── SYNOPSIS.md         # This document
├── release/
│   └── DancingKeys.exe # Packaged standalone application (27 MB)
└── ui/                 # React + Tailwind CSS frontend
    ├── src/
    │   ├── App.jsx     # Main component + circular spectrum renderer
    │   ├── main.jsx    # React entry point
    │   └── index.css   # Tailwind directives + animations
    ├── dist/           # Production build (served by Python)
    ├── package.json
    └── vite.config.js
```

---

## How to Run

### From Source
```bash
# Install Python dependencies
pip install pywinusb PyAudioWPatch websockets pystray Pillow numpy

# Build the React UI
cd ui && npm install && npm run build && cd ..

# Run (opens browser with visualizer)
python app.py

# Run headless (tray only, auto-starts strobe — used by startup)
python app.py --startup
```

### From EXE
```
Double-click release/DancingKeys.exe
```

**Normal launch:** Opens browser with the circular spectrum UI + system tray icon. Click START to begin.

**Startup mode:** When "Run at Startup" is toggled, the app registers with `--startup` flag. On boot it runs silently in the tray, auto-starts the audio engine — no browser opens. Right-click the tray icon → "Open UI" to see the visualizer anytime.

---

## Hardware Requirements

- **Mouse:** EvoFox Phantom Gaming Mouse (VID: `18F8`, PID: `1286`)
- **OS:** Windows 10/11 (WASAPI + HID API)
- **Audio:** Any audio output device (speakers, headphones)

---

*Built by reverse-engineering a $15 gaming mouse into an audio-reactive light show.*
