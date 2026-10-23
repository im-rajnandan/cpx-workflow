from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import socket
import queue
import threading
from urllib.parse import urlsplit

from .common import CpxError, display
from .config import Config
from .importer import import_problem, open_editor

MAX_REQUEST = 8 * 1024 * 1024


def make_server(cfg: Config, *, open_files: bool = True, port: int | None = None) -> HTTPServer:
    # Acknowledge durable imports before starting Zed (Companion defaults to a
    # 500 ms request timeout). One bounded worker also handles cold editor startup.
    openings = queue.Queue(maxsize=64)
    def opener():
        while True:
            path = openings.get()
            if path is None:
                return
            paths = [path]
            while True:
                try:
                    item = openings.get_nowait()
                except queue.Empty:
                    break
                if item is None:
                    return
                paths.append(item)
            open_editor(cfg, *paths)

    class Server(HTTPServer):
        def server_close(self):
            super().server_close()
            if open_files:
                try:
                    openings.put_nowait(None)
                except queue.Full:
                    pass

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, fmt, *args):
            pass

        def reply(self, code, value):
            data = json.dumps(value).encode()
            self.send_response(code)
            origin = self.headers.get("Origin", "")
            if origin.startswith(("chrome-extension://", "moz-extension://")):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

        def valid_request(self):
            host = self.headers.get("Host", "")
            if host not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
                self.reply(403, {"error": "Invalid Host header"})
                return False
            origin = self.headers.get("Origin", "")
            if origin and not origin.startswith(("chrome-extension://", "moz-extension://")):
                self.reply(403, {"error": "Only extension or local clients are permitted"})
                return False
            if self.path != "/":
                self.reply(404, {"error": "Use POST /"})
                return False
            return True

        def do_OPTIONS(self):
            if self.valid_request():
                self.reply(200, {})

        def do_POST(self):
            if not self.valid_request():
                return
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                self.reply(400, {"error": "Exactly one Content-Length header is required; chunked requests are unsupported"})
                return
            try:
                size = int(self.headers.get("Content-Length", ""))
            except ValueError:
                self.reply(400, {"error": "Invalid Content-Length"})
                return
            if not 0 < size <= MAX_REQUEST:
                self.reply(413, {"error": "Request must be 1 byte..8 MiB"})
                return
            try:
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise CpxError("Incomplete request")
                value = json.loads(raw.decode("utf-8"))
                source = import_problem(cfg, value, open_file=False)
                print("Imported: " + display(str(source)), flush=True)
                self.reply(200, {"status": "ok", "source": str(source)})
                if open_files:
                    try:
                        openings.put_nowait(source)
                    except queue.Full:
                        print("Zed open queue is full; imported source is saved at the printed path", flush=True)
            except (CpxError, OSError, ValueError, RecursionError) as exc:
                self.reply(400, {"error": str(exc)})

    try:
        server = Server(("127.0.0.1", cfg.port if port is None else port), Handler)
        if open_files:
            threading.Thread(target=opener, name="cpx-zed-opener", daemon=True).start()
        return server
    except OSError as exc:
        raise CpxError(f"Cannot listen on 127.0.0.1:{cfg.port if port is None else port}: {exc}. Another receiver may be running; choose --port or stop it.") from exc


def listen(cfg: Config, *, open_files: bool = True, port: int | None = None):
    with make_server(cfg, open_files=open_files, port=port) as server:
        print(f"Competitive Companion → http://127.0.0.1:{server.server_port}/ · Ctrl+C stops", flush=True)
        server.serve_forever(poll_interval=0.5)
