"""Pair this device with BariStore from a-Shell: python3 pair.py

Opens a small page in a-Shell's own browser. Its Start button starts a
silent sound and Picture in Picture (they keep a-Shell running while Settings
is in front, and the Picture in Picture shows the code) and the announcement.
Then Settings › Privacy & Security › Developer Mode › "Pair with BariStore",
the code from the Picture in Picture, and pairing.plist is in data/."""

import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from pairing import VERSION, announcer, ways  # noqa: E402

DATA = os.path.join(HERE, "data")


class Lab:
    def __init__(self, name, way_ids):
        self.name, self.way_ids = name, way_ids
        self.ann = None
        self.state, self.text = "idle", ""
        self.lines = []
        self.lock = threading.Lock()

    def log(self, text):
        line = "%s %s" % (time.strftime("%H:%M:%S"), text)
        with self.lock:
            self.lines = (self.lines + [line])[-200:]
        print(line, flush=True)

    def on_state(self, state, text):
        self.state, self.text = state, text

    def start(self):
        if self.ann and self.ann.state in ("announcing", "connected", "code", "wrong"):
            return
        self.ann = announcer.Announcer(DATA, self.name, self.way_ids, on_state=self.on_state, on_log=self.log)
        self.ann.start()

    def stop(self):
        if self.ann:
            self.ann.stop()
        self.state, self.text = "idle", ""

    def snapshot(self):
        return {"state": self.state, "text": self.text, "log": self.lines[-40:], "version": VERSION,
                "paired": bool(self.ann and self.ann.peer)}


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # The web view drops a request it no longer needs (a poll cut short
        # when a-Shell goes to the background): not worth a traceback in the
        # terminal (owner, 2026-11-30).
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype):
        body = body.encode() if isinstance(body, str) else body
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _local(self):
        return (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self._local():
            return self._send(403, "", "text/plain")
        if self.path == "/":
            with open(os.path.join(HERE, "page.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/state":
            return self._send(200, json.dumps(self.server.lab.snapshot()), "application/json")
        self._send(404, "", "text/plain")

    def do_POST(self):
        # A header only this page sends: no other web page can start or stop it.
        if not self._local() or self.headers.get("X-Lab") != "1":
            return self._send(403, "", "text/plain")
        lab = self.server.lab
        if self.path == "/start":
            lab.start()
        elif self.path == "/stop":
            lab.stop()
        elif self.path == "/quit":
            lab.stop()
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            return self._send(404, "", "text/plain")
        self._send(200, json.dumps({"ok": True}), "application/json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="BariStore")
    ap.add_argument("--ways", default=",".join(ways.DEFAULT), help="any of: " + ", ".join(ways.WAYS))
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    lab = Lab(args.name, [w for w in args.ways.split(",") if w in ways.WAYS])
    srv = Server(("127.0.0.1", args.port), Handler)
    srv.lab = lab
    url = "http://127.0.0.1:%d/" % srv.server_address[1]
    print("BariStore pairing %s: %s  (Ctrl-C ends it)" % (VERSION, url), flush=True)
    if not args.no_browser:
        os.system('internalbrowser "%s"' % url)   # a-Shell's own web view
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    lab.stop()


if __name__ == "__main__":
    main()
