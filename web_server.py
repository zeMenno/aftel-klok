"""
Local HTTP server to view the countdown clock in a browser (same WiFi).
Serves GET / (HTML), GET /api/state (JSON), GET /api/image (current photo). Runs in a daemon thread.
"""
import json
import socket
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Optional

from model import AppModel

# MIME types for image extensions
_IMAGE_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}


def format_time(seconds: int) -> str:
    """Format seconds as HH:MM:SS."""
    s = max(0, seconds)
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    return f"{h:02d}:{m:02d}:{sec:02d}"


def get_local_ip() -> str:
    """Return the local network IP (for same-WiFi access). Fallback to 127.0.0.1."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "127.0.0.1"


# HTML page: black background, white text, same look as clock_window. Polls /api/state every second.
# Supports wall-clock mode, font size, and warning colours.
_CLOCK_HTML = """<!DOCTYPE html>
<html lang="nl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Aftelklok</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; padding: 20px; background: #000; color: #fff; font-family: "Segoe UI", sans-serif; min-height: 100vh; display: flex; flex-direction: column; align-items: center; justify-content: center; }
    .title { font-size: 24px; margin-bottom: 10px; }
    .time { font-family: Consolas, monospace; margin: 20px 0; }
    .message { font-size: 20px; margin-top: 10px; }
    .clock-image { object-fit: contain; }
  </style>
</head>
<body>
  <div class="title" id="title"></div>
  <div class="time" id="time">00:00:00</div>
  <div class="message" id="message"></div>
  <img class="clock-image" id="clockimage" alt="" style="display: none; max-width: 90%; max-height: 200px; margin-top: 16px; border-radius: 8px;" />
  <script>
    function fmt(sec) {
      sec = Math.max(0, sec);
      var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
      return (h < 10 ? '0' : '') + h + ':' + (m < 10 ? '0' : '') + m + ':' + (s < 10 ? '0' : '') + s;
    }
    function wallClockStr() {
      var now = new Date();
      var h = now.getHours(), m = now.getMinutes();
      return (h < 10 ? '0' : '') + h + ':' + (m < 10 ? '0' : '') + m;
    }
    function update() {
      fetch('/api/state').then(function(r) { return r.json(); }).then(function(d) {
        document.getElementById('title').textContent = d.current_title || '';
        var timeEl = document.getElementById('time');
        var fontSize = (d.clock_font_size || 72) + 'px';
        timeEl.style.fontSize = fontSize;
        if (d.show_wall_clock) {
          timeEl.textContent = wallClockStr();
          timeEl.style.color = '#fff';
        } else {
          timeEl.textContent = fmt(d.current_seconds);
          var sec = d.current_seconds;
          var crit = d.critical_threshold_seconds !== undefined ? d.critical_threshold_seconds : 30;
          var warn = d.warning_threshold_seconds !== undefined ? d.warning_threshold_seconds : 60;
          if (sec <= crit) timeEl.style.color = '#c62828';
          else if (sec <= warn) timeEl.style.color = '#ed6c02';
          else timeEl.style.color = '#fff';
        }
        document.getElementById('message').textContent = d.current_message || '';
        var img = document.getElementById('clockimage');
        if (d.has_image) {
          img.style.display = 'block';
          img.src = '/api/image?t=' + (d.image_timestamp || Date.now());
        } else {
          img.style.display = 'none';
          img.removeAttribute('src');
        }
      }).catch(function() {});
    }
    update();
    setInterval(update, 1000);
  </script>
</body>
</html>
"""


class _ClockHandler(BaseHTTPRequestHandler):
    """Request handler; model is set by ClockWebServer before serve_forever."""
    model: Optional[AppModel] = None

    def log_message(self, format: str, *args: object) -> None:
        """Suppress default request logging to avoid cluttering console."""
        pass

    def do_GET(self) -> None:
        if self.path == "/" or self.path.startswith("/index.html"):
            self._serve_clock_page()
        elif self.path == "/api/state":
            self._serve_api_state()
        elif self.path.startswith("/api/image"):
            self._serve_api_image()
        else:
            self.send_error(404, "Not found")

    def _serve_clock_page(self) -> None:
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(_CLOCK_HTML.encode("utf-8"))

    def _serve_api_state(self) -> None:
        m = _ClockHandler.model
        if m is None:
            data = {
                "current_seconds": 0,
                "current_title": "",
                "current_message": "",
                "has_image": False,
                "clock_font_size": 72,
                "warning_threshold_seconds": 60,
                "critical_threshold_seconds": 30,
                "show_wall_clock": False,
            }
        else:
            has_image = bool(m.current_image_path and Path(m.current_image_path).is_file())
            data = {
                "current_seconds": m.current_seconds,
                "current_title": m.current_title,
                "current_message": m.current_message,
                "has_image": has_image,
                "image_timestamp": int(Path(m.current_image_path).stat().st_mtime) if has_image and m.current_image_path else None,
                "clock_font_size": m.clock_font_size,
                "warning_threshold_seconds": m.warning_threshold_seconds,
                "critical_threshold_seconds": m.critical_threshold_seconds,
                "show_wall_clock": m.show_wall_clock,
            }
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_api_image(self) -> None:
        m = _ClockHandler.model
        if m is None or not m.current_image_path:
            self.send_error(404, "Not found")
            return
        path = Path(m.current_image_path)
        if not path.is_file():
            self.send_error(404, "Not found")
            return
        try:
            raw = path.read_bytes()
        except OSError:
            self.send_error(500, "Error reading image")
            return
        mime = _IMAGE_MIME.get(path.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class ClockWebServer:
    """Starts/stops the HTTP server in a daemon thread. Binds to 0.0.0.0 for LAN access."""

    def __init__(self, model: AppModel) -> None:
        self.model = model
        self._server: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._port: int = 8080

    def start(self, port: int = 8080) -> bool:
        """Start the server on the given port. Returns True if started, False if already running or bind failed."""
        if self._server is not None:
            return False
        self._port = port
        _ClockHandler.model = self.model
        try:
            self._server = HTTPServer(("0.0.0.0", port), _ClockHandler)
        except OSError:
            _ClockHandler.model = None
            return False
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        """Stop the server if running."""
        if self._server is None:
            return
        self._server.shutdown()
        self._server = None
        self._thread = None
        _ClockHandler.model = None

    def is_running(self) -> bool:
        return self._server is not None

    def get_port(self) -> int:
        return self._port

    @staticmethod
    def get_local_url(port: int) -> str:
        return f"http://{get_local_ip()}:{port}"

    @staticmethod
    def get_localhost_url(port: int) -> str:
        return f"http://localhost:{port}"
