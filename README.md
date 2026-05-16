# Dancing Keys 🎵🖱️

> **Real-time audio-reactive RGB strobe controller for the EvoFox Phantom Gaming Mouse, built entirely from reverse-engineered USB HID protocols.**

![Dancing Keys UI](ui/public/favicon.svg) *(Imagine a beautiful pulsing circular spectrum here!)*

**Dancing Keys** is a standalone Windows desktop application that captures system audio in real-time, detects musical beats using spectral flux onset detection, and strobes the RGB lighting of an EvoFox Phantom gaming mouse in perfect sync with the music. 

The project involved reverse-engineering a proprietary USB HID protocol from scratch, building a low-latency audio analysis pipeline in Python, and packaging everything into a polished PyQt6 native desktop app with a React + Tailwind CSS visualizer frontend.

**Tech Stack:** Python · React · Tailwind CSS · WebSocket · NumPy · PyAudio (WASAPI) · USB HID · PyQt6 · PyInstaller

---

## Features

- **Zero-Config Beat Detection**: Uses an advanced spectral flux onset detection algorithm (similar to industry-standard libraries) to automatically adapt to any genre of music. No sliders, no tweaking—it just works.
- **True System Audio Capture**: Hooks directly into Windows WASAPI to listen to what your speakers are playing (Spotify, YouTube, Games) without needing a microphone.
- **Standalone Native App**: Runs as a seamless, frameless PyQt6 desktop application. No clunky browsers.
- **Ultra-Low Latency**: Optimized to provide <20ms total latency from audio playing to the physical mouse LED flashing.
- **Non-Intrusive**: Custom HID implementation via `pywinusb` talks to the mouse's lighting interface *without* blocking or interfering with your cursor movements or clicks.
- **Run at Startup & System Tray**: Minimizes to the system tray and can automatically start with Windows, running silently in the background.

---

## The Hardware Constraint (The "DPI Trap")

Through reverse-engineering the USB traffic via Wireshark, I discovered the EvoFox Phantom's LED colors are physically tied to its DPI sensitivity profiles. Sending a command to change the color also overwrites the user's cursor sensitivity. 

**The Solution:** Dancing Keys abandons multi-color mode entirely. Instead, it creates a high-frequency **strobe effect** using only the hardware's native `ON/OFF` lighting commands (`0x13`/`0x17`). This preserves the user's chosen sensitivity and keeps the physical DPI buttons perfectly functional while delivering an intense, audio-reactive light show.

---

## Architecture

1. **Python Backend**: Captures audio via WASAPI loopback, calculates 64-bin FFT and spectral flux, detects beats, and sends HID packets to the mouse.
2. **WebSocket Server**: Streams the 30fps FFT data and beat intensity to the frontend.
3. **React Frontend**: Renders a stunning 6-layer circular ribbon spectrum visualization on an HTML5 Canvas.
4. **PyQt6 Wrapper**: Wraps the React UI into a native, standalone Windows application.

---

## How to Run

### From Pre-built Executable
If you have the compiled `DancingKeys.exe` (built via PyInstaller):
1. Simply double-click the `.exe`. 
2. The audio engine starts automatically.
3. Close the window to minimize it to the system tray.

### From Source
You need Python 3.10+ and Node.js installed.

```bash
# 1. Install Python dependencies
pip install pywinusb PyAudioWPatch websockets pystray Pillow numpy PyQt6 PyQt6-WebEngine

# 2. Build the React UI
cd ui
npm install
npm run build
cd ..

# 3. Run the application
python app.py
```

*To run silently in the system tray on startup, use `python app.py --startup`.*

---

## Hardware Requirements

- **Mouse:** EvoFox Phantom Gaming Mouse (VID: `18F8`, PID: `1286`)
- **OS:** Windows 10/11 (Requires WASAPI and Windows HID API)
- **Audio:** Any default audio output device

---

*Built by reverse-engineering a $15 gaming mouse into an audio-reactive light show.*
