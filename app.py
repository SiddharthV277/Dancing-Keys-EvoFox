"""
Dancing Keys - Backend Server
==============================
Serves the React UI in a native desktop window via PyQt6,
plus WebSocket for real-time beat data.
Handles: HID mouse control, WASAPI audio capture, onset detection,
system tray, and Windows startup registration.
"""

import asyncio
import json
import threading
import time
import sys
import os
import winreg
import http.server
import numpy as np
from collections import deque
from pathlib import Path

try:
    import pywinusb.hid as hid
except ImportError:
    print("pip install pywinusb"); sys.exit(1)
try:
    import pyaudiowpatch as pyaudio
except ImportError:
    print("pip install PyAudioWPatch"); sys.exit(1)
try:
    import websockets
except ImportError:
    print("pip install websockets"); sys.exit(1)
try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    print("pip install pystray Pillow"); sys.exit(1)

# PyQt6 for native window
try:
    from PyQt6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtCore import QUrl, QTimer, Qt
except ImportError:
    print("pip install PyQt6 PyQt6-WebEngine"); sys.exit(1)

# ── Config ──────────────────────────────────────────────────────────
APP_NAME = "Dancing Keys"
MOUSE_VID = 0x18F8
MOUSE_PID = 0x1286
STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
STARTUP_REG_KEY = "DancingKeys"
WS_PORT = 8765
HTTP_PORT = 5173

CMD_ON  = [0x07, 0x13, 0x7f, 0x13, 0x0f, 0x00, 0x00, 0x00]
CMD_OFF = [0x07, 0x13, 0x7f, 0x17, 0x0f, 0x00, 0x00, 0x00]
CMD_RESET = [0x07, 0x09, 0x00, 0xcb, 0x0f, 0x00, 0x00, 0x00]

UI_DIR = Path(__file__).parent / "ui" / "dist"


# ── Onset Detector ──────────────────────────────────────────────────
class OnsetDetector:
    def __init__(self, buf_size=512, sample_rate=48000):
        self.buf_size = buf_size
        self.prev_spectrum = None
        self.flux_history = deque(maxlen=50)
        self.last_onset = 0
        self.threshold_mult = 1.3
        self.cooldown = 0.055

    def process(self, audio_chunk):
        sig = audio_chunk.astype(np.float32) / 32768.0
        if len(sig) > self.buf_size:
            sig = sig[:self.buf_size]
        spectrum = np.abs(np.fft.rfft(sig * np.hanning(len(sig))))
        if self.prev_spectrum is None:
            self.prev_spectrum = spectrum
            return False, 0.0
        flux = float(np.sum(np.maximum(spectrum - self.prev_spectrum, 0)))
        self.prev_spectrum = spectrum
        self.flux_history.append(flux)
        if len(self.flux_history) < 8:
            return False, 0.0
        hist = list(self.flux_history)
        thresh = float(np.median(hist) + self.threshold_mult * np.std(hist))
        now = time.time()
        is_onset = (flux > thresh and flux > 0.008 and
                    now - self.last_onset > self.cooldown)
        if is_onset:
            self.last_onset = now
        strength = min(flux / (thresh + 1e-10), 3.0) / 3.0
        return is_onset, float(strength)


# ── Mouse ───────────────────────────────────────────────────────────
class MouseController:
    def __init__(self):
        filt = hid.HidDeviceFilter(vendor_id=MOUSE_VID, product_id=MOUSE_PID)
        self.device = None
        self._lock = threading.Lock()
        self.is_on = True
        for d in filt.get_devices():
            try:
                d.open()
                for r in d.find_feature_reports():
                    if r.report_id == 0x07:
                        self.device = d
                        self.report = r
                        break
                if self.device: break
                d.close()
            except Exception:
                pass
        if not self.device:
            raise RuntimeError("EvoFox mouse not found")

    def on(self):
        with self._lock:
            if not self.is_on:
                self.report.set_raw_data(CMD_ON); self.report.send(); self.is_on = True

    def off(self):
        with self._lock:
            if self.is_on:
                self.report.set_raw_data(CMD_OFF); self.report.send(); self.is_on = False

    def cleanup(self):
        with self._lock:
            self.report.set_raw_data(CMD_RESET); self.report.send(); time.sleep(0.05)
            self.report.set_raw_data(CMD_ON); self.report.send(); time.sleep(0.05)
            self.device.close()


# ── Audio Engine ────────────────────────────────────────────────────
class AudioEngine:
    def __init__(self, mouse):
        self.mouse = mouse
        self.running = False
        self.beat_intensity = 0.0
        self.is_beat = False
        self.fft_bins = [0.0] * 64  # 64 frequency bins for visualizer
        self._thread = None
        self._stop = threading.Event()

    def start(self):
        if self.running: return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        self.running = True

    def stop(self):
        if not self.running: return
        self._stop.set()
        if self._thread: self._thread.join(timeout=3)
        self.running = False
        self.mouse.on()

    def _loop(self):
        p = pyaudio.PyAudio()
        try:
            wi = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            spk = p.get_device_info_by_index(wi["defaultOutputDevice"])
            if not spk["isLoopbackDevice"]:
                for lb in p.get_loopback_device_info_generator():
                    if spk["name"] in lb["name"]:
                        spk = lb; break
            CHUNK = 512
            RATE = int(spk["defaultSampleRate"])
            stream = p.open(format=pyaudio.paInt16, channels=spk["maxInputChannels"],
                            rate=RATE, input=True, frames_per_buffer=CHUNK,
                            input_device_index=spk["index"])
            detector = OnsetDetector(buf_size=CHUNK, sample_rate=RATE)
            last_onset = 0
            HOLD = 0.08
            NUM_BINS = 64
            smooth_bins = np.zeros(NUM_BINS)

            while not self._stop.is_set():
                raw = stream.read(CHUNK, exception_on_overflow=False)
                data = np.frombuffer(raw, dtype=np.int16)
                now = time.time()

                # FFT for visualizer (log-scaled 64 bins)
                fft_raw = np.abs(np.fft.rfft(data.astype(np.float32) / 32768.0))
                # Group FFT bins logarithmically into NUM_BINS
                fft_len = len(fft_raw)
                log_indices = np.logspace(np.log10(1), np.log10(fft_len - 1), NUM_BINS + 1, dtype=int)
                new_bins = np.zeros(NUM_BINS)
                for i in range(NUM_BINS):
                    lo, hi = log_indices[i], max(log_indices[i] + 1, log_indices[i + 1])
                    new_bins[i] = np.mean(fft_raw[lo:hi])
                # Normalize to 0-1
                peak = np.max(new_bins) + 1e-10
                new_bins = np.clip(new_bins / peak, 0, 1)
                # Smooth with previous frame
                smooth_bins = smooth_bins * 0.3 + new_bins * 0.7
                self.fft_bins = [round(float(v), 3) for v in smooth_bins]

                is_onset, strength = detector.process(data)
                self.is_beat = is_onset
                if is_onset:
                    self.beat_intensity = max(self.beat_intensity, 0.3 + strength * 0.7)
                    if self.mouse:
                        self.mouse.off()
                    last_onset = now
                else:
                    self.beat_intensity *= 0.87
                    if now - last_onset > HOLD:
                        if self.mouse:
                            self.mouse.on()
            stream.stop_stream(); stream.close()
        except Exception as e:
            print(f"Audio error: {e}")
        finally:
            p.terminate()


# ── Startup ─────────────────────────────────────────────────────────
def is_startup_enabled():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_READ)
        winreg.QueryValueEx(key, STARTUP_REG_KEY)
        winreg.CloseKey(key)
        return True
    except FileNotFoundError:
        return False

def set_startup(enable):
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_REG_PATH, 0, winreg.KEY_SET_VALUE)
    if enable:
        winreg.SetValueEx(key, STARTUP_REG_KEY, 0, winreg.REG_SZ,
                          f'"{sys.executable}" "{os.path.abspath(__file__)}" --startup')
    else:
        try: winreg.DeleteValue(key, STARTUP_REG_KEY)
        except FileNotFoundError: pass
    winreg.CloseKey(key)


# ── Global State ────────────────────────────────────────────────────
_shutdown_event = asyncio.Event()
_minimize_requested = False
_show_requested = False


# ── System Tray ─────────────────────────────────────────────────────
tray_icon = None

def create_tray_icon_image():
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([4, 4, 60, 60], fill=(124, 58, 237, 255))
    d.ellipse([16, 16, 48, 48], fill=(168, 85, 247, 255))
    return img

def _on_tray_open():
    """Request the main thread to show the window."""
    global _show_requested
    _show_requested = True

def _on_tray_quit():
    _shutdown_event.set()

def show_tray():
    global tray_icon
    if tray_icon: return
    menu = pystray.Menu(
        pystray.MenuItem("Open UI", lambda: _on_tray_open()),
        pystray.MenuItem("Quit", lambda: _on_tray_quit()),
    )
    tray_icon = pystray.Icon(APP_NAME, create_tray_icon_image(), APP_NAME, menu)
    threading.Thread(target=tray_icon.run, daemon=True).start()

def hide_tray():
    global tray_icon
    if tray_icon:
        tray_icon.stop()
        tray_icon = None


# ── HTTP Server (serves React build) ───────────────────────────────
class UIHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(UI_DIR), **kwargs)
    def log_message(self, format, *args):
        pass  # Suppress HTTP logs

def start_http_server():
    server = http.server.HTTPServer(("localhost", HTTP_PORT), UIHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# ── WebSocket Server ────────────────────────────────────────────────
mouse = None
engine = None
clients = set()

async def broadcast():
    global clients
    while True:
        if engine and clients:
            msg = json.dumps({
                "type": "state",
                "running": engine.running,
                "is_beat": engine.is_beat,
                "beat_intensity": round(engine.beat_intensity, 3),
                "startup_enabled": is_startup_enabled(),
                "fft": engine.fft_bins,
            })
            dead = set()
            for ws in clients:
                try: await ws.send(msg)
                except: dead.add(ws)
            clients -= dead
        await asyncio.sleep(0.033)

async def handle(websocket):
    global _minimize_requested
    clients.add(websocket)
    try:
        async for message in websocket:
            data = json.loads(message)
            cmd = data.get("cmd")
            if cmd == "set_startup":
                set_startup(bool(data.get("value", False)))
            elif cmd == "minimize":
                _minimize_requested = True
    except Exception:
        pass
    finally:
        clients.discard(websocket)


# ── PyQt6 Window ────────────────────────────────────────────────────
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setFixedSize(520, 720)
        
        # Central widget and layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # WebEngineView
        self.webview = QWebEngineView()
        self.webview.setUrl(QUrl(f"http://localhost:{HTTP_PORT}"))
        layout.addWidget(self.webview)
        
        # Timer to check for global requests (minimize/show/quit)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_requests)
        self.timer.start(100)

    def closeEvent(self, event):
        """Minimize to tray instead of closing."""
        event.ignore()
        self.hide()
        show_tray()

    def check_requests(self):
        global _minimize_requested, _show_requested
        
        if _shutdown_event.is_set():
            # If quit requested from tray or console
            QApplication.quit()
            
        if _minimize_requested:
            _minimize_requested = False
            self.hide()
            show_tray()
            
        if _show_requested:
            _show_requested = False
            self.show()
            self.raise_()
            self.activateWindow()


# ── Main Async Server Loop ──────────────────────────────────────────
async def _async_main(headless):
    """Runs the WebSocket server and manages the audio engine lifecycle."""
    global mouse, engine

    # Connect to mouse
    try:
        mouse = MouseController()
        print("[OK] Mouse connected")
    except RuntimeError:
        print("[!!] Mouse not found -- running in UI-only mode")
        mouse = None

    engine = AudioEngine(mouse)

    # Serve React UI via HTTP
    if UI_DIR.exists():
        start_http_server()
        print(f"[OK] UI server at http://localhost:{HTTP_PORT}")
    else:
        print(f"[!!] UI not built. Run: cd ui && npm run build")

    # Start WebSocket
    asyncio.create_task(broadcast())
    print(f"[OK] WebSocket on ws://localhost:{WS_PORT}")

    # Auto-start the audio engine immediately
    if engine:
        engine.start()
        print("[OK] Audio engine auto-started")

    # If headless, we still need the tray icon active
    if headless:
        show_tray()

    print("Press Ctrl+C to stop.\n")

    try:
        async with websockets.serve(handle, "localhost", WS_PORT):
            try:
                await _shutdown_event.wait()
            except asyncio.CancelledError:
                pass
    except KeyboardInterrupt:
        _shutdown_event.set()
    finally:
        if engine and engine.running:
            engine.stop()
        if mouse:
            try: mouse.cleanup()
            except: pass
        hide_tray()
        print("\n[STOP] Server stopped. Mouse reset.")

def _run_async_server(headless):
    """Entry point for the async server thread."""
    asyncio.run(_async_main(headless))


# ── Application Entry Point ─────────────────────────────────────────
def main():
    print("=" * 45)
    print("  Dancing Keys -- Control Server")
    print("=" * 45)

    headless = "--startup" in sys.argv

    # Start the async server (WebSocket + audio engine) in a background thread
    server_thread = threading.Thread(target=_run_async_server, args=(headless,), daemon=True)
    server_thread.start()

    # Wait briefly for HTTP server to bind
    time.sleep(1.0)

    # Main thread runs the PyQt event loop (or nothing if headless)
    if headless:
        # In headless mode, just wait for the shutdown event
        try:
            while not _shutdown_event.is_set():
                time.sleep(0.5)
        except KeyboardInterrupt:
            _shutdown_event.set()
    else:
        # Launch PyQt6 application
        app = QApplication(sys.argv)
        app.setApplicationName(APP_NAME)
        
        window = MainWindow()
        window.show()
        
        # This blocks until QApplication.quit() is called
        sys.exit(app.exec())

if __name__ == "__main__":
    main()
