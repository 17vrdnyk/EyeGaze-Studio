"""Loopback-only dashboard. Serving the UI never opens a camera or enables HID."""

import argparse
import json
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from serial.tools.list_ports import comports

from .fit import POINTS
from .settings import DEFAULT, FIELDS
from .studio import Studio

ROOT = Path(__file__).resolve().parents[1] / "web"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


def encode(data):
    return json.dumps(data, allow_nan=False, default=lambda x: x.item()).encode()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, raw, mime="application/json", code=200):
        self.send_response(code)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def safe(self, post=False):
        host = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == host and (
            not post
            or (
                self.headers.get("Origin") == "http://" + host
                and self.headers.get("X-EyeGaze") == self.server.token
            )
        )

    def do_GET(self):
        if not self.safe():
            return self.send_error(403)
        path = self.path.split("?")[0]
        if path in ASSETS:
            file, mime = ASSETS[path]
            return self.reply((ROOT / file).read_bytes(), mime)
        s = self.server.studio
        with s.lock:
            if path == "/config":
                data = encode(
                    dict(
                        fields=FIELDS,
                        cfg=s.cfg,
                        defaults=DEFAULT,
                        token=self.server.token,
                        points=POINTS,
                        ports=[p.device for p in comports()],
                    )
                )
            elif path == "/state":
                data = encode(s.state())
            elif path == "/frame":
                data = s.feed
            else:
                return self.send_error(404)
        if path == "/frame":
            return self.reply(data or b"", "image/jpeg", 200 if data else 204)
        self.reply(data)

    def do_POST(self):
        if self.path != "/control" or not self.safe(True):
            return self.send_error(403)
        s = self.server.studio
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 < n < 16000:
                raise ValueError("Invalid command size")
            data = json.loads(self.rfile.read(n))
            if not isinstance(data, dict):
                raise ValueError("Expected a dashboard command.")
            with s.lock:
                if data.get("action") == "shutdown":
                    s.reset("idle")
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                else:
                    s.control(data)
            self.reply(b'{"ok":true}')
        except (
            ValueError,
            RuntimeError,
            TypeError,
            KeyError,
            OSError,
            AttributeError,
        ) as exc:
            self.reply(encode({"error": str(exc)}), code=400)


def serve(port=0, launch=True):
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.SetProcessDPIAware()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.token = secrets.token_urlsafe(24)
    s = server.studio = Studio()
    worker = threading.Thread(target=s.run, daemon=True)
    worker.start()
    url = f"http://127.0.0.1:{server.server_port}/"
    print("EyeGaze Studio", url, "  |  Ctrl+C to stop", flush=True)
    if launch:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        s.stopped.set()
        worker.join(1)
        with s.lock:
            s.reset("idle")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, default=0)
    cli.add_argument("--no-browser", action="store_true")
    a = cli.parse_args()
    serve(a.port, not a.no_browser)
