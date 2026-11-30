"""The page's server: 127.0.0.1 only. The page (ui.html), a JSON API, and the
live video (hls.py) for a-Shell's own player."""

import json
import os
import random
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import hls

HERE = os.path.dirname(os.path.abspath(__file__))


def to_pasteboard(text):
    """Through a-Shell's `pbcopy`: the page's own clipboard calls do not work
    in a-Shell's web view (owner, 2026-11-29: "log kopyalanmıyor")."""
    try:
        subprocess.run(["pbcopy"], input=text.encode(), timeout=10, check=True)
        return True
    except Exception:
        pass
    try:
        with os.popen("pbcopy", "w") as p:
            p.write(text)
        return True
    except Exception:
        return False


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, lab, port=0):
        self.lab = lab
        self.quit = threading.Event()
        super().__init__(("127.0.0.1", port), Handler)
        self.port = self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    server_version = "BariStoreLab"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj))

    def _host_ok(self):
        return (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost", "[::1]")

    def _file(self, name, download):
        path = os.path.join(self.server.lab.dir, name)
        if not os.path.exists(path):
            return self._send(404, "not there yet", "text/plain")
        with open(path, "rb") as f:
            return self._send(200, f.read(), "application/x-plist",
                              {"Content-Disposition": "attachment; filename=%s" % download})

    def do_GET(self):
        lab = self.server.lab
        path = self.path.split("?")[0]
        if not self._host_ok():
            return self._send(403, "bad host", "text/plain")
        try:
            if path in ("/", "/index.html"):
                with open(os.path.join(HERE, "ui.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if path == "/api/state":
                return self._json(lab.state())
            if path == "/api/report.txt":
                return self._send(200, lab.report(), "text/plain; charset=utf-8")
            if path == "/api/pairing.plist":
                return self._file("pairing.plist", "pairing.plist")
            if path == "/api/pairing-remote-only.plist":
                return self._file("pairing-remote-only.plist", "PairingFile_RemoteRP.plist")
            if path.startswith("/pip/"):
                return self._pip(path[5:])
        except Exception as e:
            return self._send(500, "error: %s" % e, "text/plain")
        self._send(404, "not found", "text/plain")

    def _pip(self, name):
        pip = self.server.lab.pip
        stream = pip.stream
        if stream is None:
            return self._send(404, "no stream", "text/plain")
        agent = self.headers.get("User-Agent")
        if name in ("live.m3u8", "master.m3u8"):
            text = stream.playlist() if name == "live.m3u8" else \
                "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=3000000,RESOLUTION=%dx%d\nlive.m3u8\n" % (hls.W, hls.H)
            pip.note_request(name, agent, 200)
            return self._send(200, text, "application/vnd.apple.mpegurl")
        m = re.fullmatch(r"seg(\d+)\.ts", name)
        data = stream.segment(int(m.group(1))) if m else None
        pip.note_request(name, agent, 200 if data is not None else 404)
        if data is None:
            return self._send(404, "no such segment", "text/plain")
        return self._send(200, data, "video/MP2T")

    def do_POST(self):
        lab = self.server.lab
        path = self.path.split("?")[0]
        if not self._host_ok() or self.headers.get("X-Lab") != "1":
            return self._send(403, "forbidden", "text/plain")
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except (ValueError, OSError):
            return self._send(400, "bad request", "text/plain")
        try:
            if path == "/api/start":
                att = lab.start(body.get("kind", "all"), body.get("ids") or [], body.get("options") or {})
                return self._json({"ok": True, "attempt": att.id})
            if path == "/api/stop":
                lab.stop()
                return self._json({"ok": True})
            if path == "/api/check":
                return self._json({"ok": lab.run_check()})
            if path == "/api/scan":
                lab.scan(body.get("ip", ""))
                return self._json({"ok": True})
            if path == "/api/verdict":
                return self._json({"ok": lab.set_verdict(body.get("id", ""), body.get("verdict"))})
            if path == "/api/mark":
                return self._json({"ok": lab.mark_lane(body.get("id", ""), body.get("tag", ""), body.get("value", ""))})
            if path == "/api/pin":
                return self._json({"ok": lab.submit_pin(str(body.get("pin", "")))})
            if path == "/api/alive":
                lab.page_alive(body)
                return self._json({"ok": True})
            if path == "/api/display":
                b = lab.board
                with b.lock:
                    for k, v in (body.get("channels") or {}).items():
                        if k in b.channels:
                            b.channels[k] = bool(v)
                    if body.get("pip_mode") in ("web", "http", "file", "off"):
                        b.pip_mode = body["pip_mode"]
                return self._json({"ok": True})
            if path == "/api/test-code":
                if body.get("clear"):
                    lab.board.set("idle")
                else:
                    lab.board.set("code", "%06d" % random.SystemRandom().randrange(10 ** 6), text="test")
                return self._json({"ok": True})
            if path == "/api/player":
                if body.get("action") == "stop":
                    lab.pip.stop()
                    return self._json({"ok": True})
                mode = body.get("mode") if body.get("mode") in ("http", "file") else "http"
                return self._json({"ok": True, "played": lab.pip.start(self.server.port, mode, True)})
            if path == "/api/copy":
                text = lab.report() if body.get("what") == "report" else "\n".join(lab.log.tail(400))
                saved = os.path.join(lab.dir, "report.txt")
                with open(saved, "w") as f:
                    f.write(text)
                return self._json({"ok": to_pasteboard(text), "file": saved, "chars": len(text)})
            if path == "/api/quit":
                lab.stop()
                self.server.quit.set()
                return self._json({"ok": True})
        except Exception as e:
            return self._json({"ok": False, "error": str(e)}, 500)
        self._send(404, "not found", "text/plain")
