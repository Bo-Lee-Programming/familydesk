"""FamilyDesk local server (Python standard library + Pillow; AI through a local Ollama).

    python server.py                       -> http://127.0.0.1:8770
    python server.py --lan                 -> also reachable from a phone on the same Wi-Fi
    python server.py --today 2026-11-22    -> fixed "today" for reproducible demos

Data stays in ./data (SQLite + the photos you add). The requests themselves are answered in familydesk/app.py.
"""
import argparse
import mimetypes
import socket
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from familydesk.app import App  # noqa: E402
from noticelens import pipeline  # noqa: E402

STATIC = HERE / "static"
LOCK = threading.Lock()
APP = None


def warm_up():
    """Load the model into memory at start so the family's first photo is not the slow one."""
    try:
        pipeline._call("Reply with OK.", None, False)
        print("model warmed up", flush=True)
    except Exception as e:  # AI not running yet: the page will say so
        print("warm-up skipped:", e, flush=True)


class H(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("application/json", "text/")) else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _api(self, method, body=b""):
        if self.path == "/api/health":  # may wait on Ollama: do not hold the lock
            return self._send(*APP.answer(method, self.path, body))
        with LOCK:
            out = APP.answer(method, self.path, body)
        self._send(*out)

    def do_GET(self):
        path = self.path.partition("?")[0]
        if path.startswith("/api/"):
            return self._api("GET")
        f = STATIC / (path.lstrip("/") or "index.html")
        if f.is_file() and STATIC in f.resolve().parents:
            return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self._send(404, b'{"error": "not found"}', "application/json")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        if n > 15_000_000:
            self.close_connection = True
            return self._send(400, b'{"ok": false, "error": "bad_size"}', "application/json")
        self._api("POST", self.rfile.read(n) if n > 0 else b"")


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    global APP
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--lan", action="store_true")
    ap.add_argument("--today")
    a = ap.parse_args()
    phone = f"http://{lan_ip()}:{a.port}" if a.lan else None
    APP = App(date.fromisoformat(a.today) if a.today else None, phone)
    threading.Thread(target=warm_up, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0" if a.lan else "127.0.0.1", a.port), H)
    print(f"FamilyDesk on http://127.0.0.1:{a.port}" + (f"  (phone: {phone})" if phone else ""),
          f"| model {pipeline.MODEL} at {pipeline.OLLAMA_URL}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
