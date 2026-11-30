"""The lab: the network as this device sees it, attempts, checks, the board
the code is shown on, a watch on a-Shell being suspended, the report."""

import json
import os
import platform
import sys
import threading
import time

from . import VERSION, attempt, crypto, diag, display, mdns, netinfo, probe, transports

DEFAULTS = {"name": "BariStore", "tag_names": True, "identity": "fresh", "ttl": 120, "interval": 3,
            "shape": "classic", "addr": "match", "custom_addr": "", "code_mode": "m1", "port": 0, "ip": ""}


def data_dir():
    """Next to the lab's own files: where it was installed is writable (in
    a-Shell `~` is the read-only app container)."""
    if os.environ.get("LAB_DATA"):
        return os.environ["LAB_DATA"]
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
    for d in (here, os.path.join(os.path.expanduser("~"), "Documents", "BariStore", "data")):
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except OSError:
            continue
    return here


class Log:
    def __init__(self, path):
        self.path = path
        self.lines = []
        self.lock = threading.Lock()

    def __call__(self, text):
        line = "%s %s" % (time.strftime("%H:%M:%S"), text)
        with self.lock:
            self.lines.append(line)
            del self.lines[:-400]
            try:
                with open(self.path, "a") as f:
                    f.write(line + "\n")
            except OSError:
                pass

    def tail(self, n=150):
        with self.lock:
            return list(self.lines[-n:])


def env_info():
    info = {"python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine(),
            "crypto": crypto.BACKEND, "a_shell": bool(os.environ.get("APPDIR")), "lab": VERSION}
    try:
        import ctypes  # noqa: F401
        info["ctypes"] = True
    except ImportError:
        info["ctypes"] = False
    return info


class Lab:
    def __init__(self):
        self.dir = data_dir()
        os.makedirs(self.dir, exist_ok=True)
        self.log = Log(os.path.join(self.dir, "lab.log"))
        self.board = display.Board(self.log)
        self.pip = display.Pip(self.board, self.dir, self.log)
        self.env = env_info()
        self.lock = threading.RLock()
        self.attempt = None
        self.checking = False
        self.check = None
        self.server_port = 0
        self.page = {}
        self.suspensions = []
        self.results = self._load_results()
        self.info = {}
        self.ctx = None
        self.scan()
        self._sweep()
        threading.Thread(target=self._watch, daemon=True).start()

    # -- network ----------------------------------------------------------------

    def scan(self, ip=""):
        self.info = netinfo.discover()
        self.ctx = transports.Context(self.info, ip or None)
        w, v = self.info.get("wifi"), self.info.get("vpn")
        self.log("network: Wi-Fi %s, LocalDevVPN %s, IPv6 %s (ifconfig via %s)" % (
            (w or {}).get("addr", "none"), ("%s -> %s" % (v["addr"], v["peer"])) if v else "not seen",
            self.info.get("v6") or "none", self.info.get("how")))

    def net(self):
        i = self.info
        return {"wifi": i.get("wifi"), "vpn": i.get("vpn"), "v6": i.get("v6"), "how": i.get("how"),
                "interfaces": [{"name": x["name"], "inet": [e["addr"] + (" -> " + e["peer"] if e["peer"] else "")
                                                            for e in x["inet"]], "inet6": x["inet6"][:3]}
                               for x in i.get("interfaces", []) if x["inet"] or x["inet6"]]}

    # -- left-over announcements ------------------------------------------------------

    def _live_path(self):
        return os.path.join(self.dir, "live.json")

    def remember_live(self, att):
        try:
            with open(self._live_path(), "w") as f:
                json.dump(att.live_records(), f)
        except OSError:
            pass

    def forget_live(self, att):
        try:
            os.remove(self._live_path())
        except OSError:
            pass

    def _sweep(self):
        records = attempt.load_live(self._live_path())
        if records:
            n = attempt.sweep(self, records)
            self.log("start: %d names an earlier run left announced, withdrawn (%d goodbyes)" % (len(records), n))
            self.forget_live(None)

    # -- a-Shell suspended? -------------------------------------------------------------

    def _watch(self):
        """A second that took much longer: iOS stopped a-Shell (it was in the
        background playing nothing). Announcements stopped meanwhile, and the
        listener answered nobody."""
        last = time.time()
        while True:
            time.sleep(1.0)
            now = time.time()
            gap = now - last - 1.0
            last = now
            if gap > 2.5:
                self.note_gap(gap, now)

    def note_gap(self, gap, now=None):
        self.suspensions.append({"at": now or time.time(), "seconds": round(gap, 1)})
        del self.suspensions[:-20]
        a = self.attempt
        text = "a-Shell was suspended for %.0f s: nothing was announced and no connection answered" % gap
        if a and a.live():
            a.suspended += gap
            a.event("warn", text + " (keep the sound or Picture in Picture going)")
        else:
            self.log(text)

    def page_alive(self, body):
        self.page = {"audio": bool(body.get("audio")), "pip": str(body.get("pip", ""))[:40],
                     "visible": bool(body.get("visible")), "at": time.time(),
                     "log": [str(x)[:80] for x in (body.get("log") or [])][-12:]}

    # -- attempts -------------------------------------------------------------------------

    def options(self, given):
        o = dict(DEFAULTS)
        o.update({k: v for k, v in (given or {}).items() if k in DEFAULTS})
        if o["shape"] not in mdns.SHAPES:
            o["shape"] = "classic"
        o["ttl"] = max(10, min(4500, int(o["ttl"] or 120)))
        o["tag_names"] = bool(o["tag_names"])
        return o

    def methods(self):
        """Every way, with what the last check said of it."""
        checked = {r["id"]: r for r in (self.check or {}).get("results", [])}
        out = []
        for spec in transports.specs(self.ctx):
            out.append(self._method(spec["id"], spec["group"], spec["title"], spec["summary"], spec.get("short"),
                                    checked.get(spec["id"])))
        dn = transports.build("dnssd", self.ctx)
        out.append(self._method("dnssd", "system", dn.title, dn.summary, None, checked.get("dnssd")))
        out.append(self._method("rawip", "system", transports.RawIp.title, transports.RawIp.summary, None,
                                checked.get("rawip")))
        return out

    def _method(self, mid, group, title, summary, short, check):
        t = transports.build(mid, self.ctx)
        refused = bool(check and check.get("send") not in (None, "ok"))
        return {"id": mid, "group": group, "title": title, "summary": summary, "short": short or mid,
                "unavailable": t.available() or "", "check": check, "through": probe.got_through(check),
                "refused": refused}

    def start(self, kind, ids, options):
        with self.lock:
            if self.attempt and self.attempt.live():
                self.attempt.stop()
            o = self.options(options)
            self.ctx = transports.Context(self.info, o["ip"] or None)
            if kind == "all":
                # every way the last check did not see refused (all of them before any check)
                ids = [m["id"] for m in self.methods() if not m["unavailable"] and not m["refused"]
                       and m["id"] != "rawip"]
                kind = "announce"
            elif kind == "reached":
                # the ways the check saw mDNSResponder take or answer
                ids = [m["id"] for m in self.methods() if m["through"]]
                kind = "announce"
            att = attempt.Attempt(self, kind, ids, o)
            self.attempt = att
            att.start()
            self._auto_pip()
            return att

    def _auto_pip(self):
        mode = self.board.pip_mode
        if mode in ("http", "file") and not self.pip.running() and self.server_port:
            threading.Thread(target=self.pip.start, args=(self.server_port, mode, True), daemon=True).start()

    def stop(self):
        with self.lock:
            if self.attempt:
                self.attempt.stop()     # also waits for the goodbyes of one that ended by itself
            self.board.set("idle")

    def mark_lane(self, att_id, tag, value):
        """The owner's word on a way: it listed, or it did nothing when tapped."""
        a = self.attempt
        if not a or a.id != att_id:
            return False
        for lane in a.lanes:
            if lane.tag == tag:
                lane.user = value if value in ("no-reaction", "not-listed", "") else ""
                a.event("info", "marked by hand: %s" % (lane.user or "cleared"), lane)
                self.finish(a)
                return True
        return False

    def submit_pin(self, pin):
        a = self.attempt
        if a and a.status == "needs_pin" and pin.strip():
            a.pin = pin.strip()
            a.pin_event.set()
            return True
        return False

    def set_verdict(self, att_id, verdict):
        with self.lock:
            if self.attempt and self.attempt.id == att_id:
                self.attempt.verdict = verdict
                self.finish(self.attempt)
                return True
            for r in self.results:
                if r.get("id") == att_id:
                    r["verdict"] = verdict
                    self._rewrite()
                    return True
        return False

    def finish(self, att):
        entry = att.summary()
        entry.update({"type": "attempt", "ts": time.time(), "net": self.net_brief()})
        entry["events"] = entry["events"][-40:]
        for i, r in enumerate(self.results):
            if r.get("id") == att.id and r.get("type") == "attempt":
                self.results[i] = entry
                self._rewrite()
                return
        self._append(entry)

    # -- check ---------------------------------------------------------------------------

    def run_check(self):
        with self.lock:
            if self.checking or (self.attempt and self.attempt.live()):
                return False
            self.checking = True
        threading.Thread(target=self._check, daemon=True).start()
        return True

    def _check(self):
        ctx = self.ctx
        ids = transports.all_ids(ctx)
        results = {}
        self.check = {"running": True, "results": [], "diag": {}, "started": time.time(), "total": len(ids)}
        queue = list(ids)
        qlock = threading.Lock()

        def worker():
            while True:
                with qlock:
                    if not queue:
                        return
                    tid = queue.pop(0)
                t = transports.build(tid, ctx)
                try:
                    r = probe.probe_transport(t)
                except Exception as e:
                    r = transports.empty_result(t)
                    r["send"] = "error: %s" % e
                results[tid] = r
                self.check["results"] = [results[i] for i in ids if i in results]
                self.log("check %s: send %s, answered %s, cache %s" % (tid, r["send"], r["replies"],
                                                                     r["cache"] or "-"))

        try:
            threads = [threading.Thread(target=worker, daemon=True) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            for name, fn in (("vpn", lambda: diag.vpn(ctx)), ("device", lambda: diag.device_services(ctx)),
                             ("rx", lambda: diag.multicast_receive(ctx))):
                try:
                    self.check["diag"][name] = fn()
                except Exception as e:
                    self.check["diag"][name] = {"error": str(e)}
        finally:
            self.check["running"] = False
            self.check["ended"] = time.time()
            self.checking = False
            self._append({"type": "check", "ts": time.time(), "net": self.net_brief(),
                          "results": self.check["results"], "diag": self.check["diag"]})

    # -- results ---------------------------------------------------------------------------

    def _path(self):
        return os.path.join(self.dir, "results.jsonl")

    def _load_results(self):
        out = []
        try:
            with open(self._path()) as f:
                for line in f:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        pass
        except OSError:
            pass
        return out[-100:]

    def _append(self, entry):
        self.results.append(entry)
        del self.results[:-100]
        try:
            with open(self._path(), "a") as f:
                f.write(json.dumps(entry) + "\n")
        except OSError:
            pass

    def _rewrite(self):
        try:
            with open(self._path(), "w") as f:
                for r in self.results:
                    f.write(json.dumps(r) + "\n")
        except OSError:
            pass

    def net_brief(self):
        w, v = self.info.get("wifi") or {}, self.info.get("vpn") or {}
        return {"wifi": w.get("addr"), "vpn": ("%s %s -> %s" % (v.get("iface"), v.get("addr"), v.get("peer")))
                if v else None}

    def report(self):
        """Everything worth sending back, as text."""
        L = ["BariStore Pairing Lab %s" % VERSION, json.dumps(self.env), "", "NETWORK",
             json.dumps(self.net(), indent=1), ""]
        c = self.check
        if c:
            L.append("CHECK")
            for r in c.get("results", []):
                L.append("  %-28s send %s | answer %s%s | cache %s" % (
                    r["id"], r["send"], r["replies"], (" (" + r["reply"][:80] + ")") if r["reply"] else "",
                    r.get("cache") or "-"))
            for name, d in (c.get("diag") or {}).items():
                L.append("  %s: %s" % (name, json.dumps(d)))
            L.append("")
        L.append("ATTEMPTS")
        for r in self.results:
            if r.get("type") != "attempt":
                continue
            L.append("- %s %s %s, paired through %s, a-Shell suspended %s s, options %s" % (
                r["id"], r["kind"], r["status"], ", ".join(p["way"] for p in r.get("pairings") or []) or "none",
                r.get("suspended"), json.dumps({k: r["options"].get(k) for k in (
                    "ttl", "interval", "shape", "addr", "identity", "code_mode")})))
            for l in r.get("lanes", []):
                L.append("    %-18s %-10s port %s addr %s sent %s failed %s %s | cache %s | connections %s %s%s%s" % (
                    l["tag"], l["state"], l["port"], ",".join(l.get("addresses") or []), l["sent"], l["failed"],
                    l["error"] or l["note"], (l["cache"] or {}).get("detail", "-"), l["connections"],
                    ",".join(l["from"]), " | pair-verify asked %d" % l["verify_asked"] if l["verify_asked"] else "",
                    " | MARKED " + l["user"] if l.get("user") else ""))
            for e in r.get("events", []):
                L.append("    %6ss %s%s" % (e["t"], ("[" + e["lane"] + "] ") if e["lane"] else "", e["text"]))
        L += ["", "PAGE " + json.dumps(self.page), "SUSPENSIONS " + json.dumps(self.suspensions),
              "PLAYER " + json.dumps({"mode": self.board.pip_mode, "counts": self.pip.counts,
                                      "requests": self.pip.requests, "played": self.pip.played}),
              "", "LOG"] + self.log.tail(250)
        return "\n".join(L)

    # -- state -----------------------------------------------------------------------------

    def state(self):
        a = self.attempt
        return {"version": VERSION, "env": self.env, "net": self.net(), "methods": self.methods(),
                "defaults": DEFAULTS, "shapes": mdns.SHAPES, "attempt": a.summary() if a else None,
                "check": self.check, "checking": self.checking, "board": self.board.snapshot(),
                "player": {"running": self.pip.running(), "mode": self.pip.mode, "counts": self.pip.counts,
                           "requests": self.pip.requests, "played": self.pip.played},
                "suspensions": self.suspensions[-5:], "page": self.page, "data_dir": self.dir,
                "results": [{k: r.get(k) for k in ("type", "id", "ts", "kind", "status", "pairings", "verdict",
                                                   "suspended")} for r in self.results[-30:]],
                "log": self.log.tail(120),
                "has_pairing": os.path.exists(os.path.join(self.dir, "pairing.plist"))}
