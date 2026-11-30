"""An attempt: BariStore announced through one or more transports at the same
time, each as a host of its own (a lane), until the device pairs or the
attempt is stopped.

Why it is built this way (the owner's device, 2026-11-29: pairing worked
through some ways, but "Pair with BariStore" did not always show, sometimes
only after leaving Settings and coming back; after one pairing the entry of
the next try stayed but did nothing when tapped, until a-Shell and Settings
were closed and some time passed; ways that had paired sometimes did not show
at all):

* A fresh host identity for every lane of every attempt. The device keeps the
  identity it paired with; an identity it already holds is not offered again,
  or its entry opens pair-verify, which a pairable host cannot answer (the
  old lab kept one identity in host.plist for every run: so the second try
  "did nothing" and the ways that had paired "did not show").
* Each lane its own name ("BariStore bc-subnet": Settings lists the ways that
  work, by name), its own TCP port (a connection says which lane brought the
  device) and its own made-up host name.
* Short-lived records: TTL 120 s (the old one was 75 minutes), sent every
  second for the first 30 s and every few seconds after. An entry an attempt
  leaves behind dies within two minutes even if no goodbye reaches the
  device (a-Shell stopped, closed or suspended), and a new attempt's entry
  shows within a second of Settings asking.
* What Settings lists is what mDNSResponder takes, and it takes a response
  that did not come as a multicast only while one of its own questions is
  open (owner's device, 0.3: the cache check said "asked: yes, unasked: no"
  for every way, and the 15 names Settings listed were exactly the 15 ways
  whose made-up host resolved while announced). So the announcement goes out
  every second while Settings' page may be open, and an entry shows within a
  second of the page asking.
* An attempt goes on after a pairing (owner, 0.3: "the system closed before
  I could try the others one by one"): the way that paired is withdrawn,
  the others stay to be tried, each pairing saved on its own.
* Each way's A record fits the way (`match`): a loopback way gives
  127.0.0.1, an IPv6 way an AAAA record of the address it was sent to, the
  others the Wi-Fi address (0.3: the entry of the IPv6 loopback way listed
  but did nothing when tapped; its A record named only the Wi-Fi address).
* Goodbyes (TTL 0) for every lane through every transport the attempt opened
  when it ends, and at the next start for whatever the last one left
  (live.json), so no dead entry points at a closed port.
* While Settings is in front, a-Shell runs only as long as it plays media:
  the page keeps a silent sound and the Picture in Picture going, and the lab
  notices when it was stopped anyway ("a-Shell was suspended for N s"), which
  is when an announcement stops and a tapped entry gets no answer.
"""

import json
import os
import random
import select
import socket
import threading
import time

from . import controller, identity, mdns, pairing, transports

FAST_FOR = 30.0
FAST_EVERY = 1.0
SERVICE = identity.SERVICE_TYPE + ".local"


def new_code():
    return "%06d" % random.SystemRandom().randrange(1000000)


def listen(port=0):
    """A TCP listener on every address (dual-stack when there is IPv6)."""
    ports = [port] if port else [random.randint(49200, 61199) for _ in range(30)]
    last = None
    for p in ports:
        if p == 62078:
            continue
        for family in (socket.AF_INET6, socket.AF_INET):
            s = None
            try:
                s = socket.socket(family, socket.SOCK_STREAM)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                if family == socket.AF_INET6:
                    s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                    s.bind(("::", p))
                else:
                    s.bind(("0.0.0.0", p))
                s.listen(4)
                s.setblocking(False)
                return s
            except OSError as e:
                last = e
                if s is not None:
                    s.close()
    raise OSError("cannot listen: %s" % transports.err_text(last))


class Lane:
    def __init__(self, attempt, transport, tag):
        self.attempt = attempt
        self.t = transport
        self.tag = tag
        o = attempt.options
        if o["identity"] == "keep":
            self.identity = identity.HostIdentity.load_or_create(os.path.join(attempt.lab.dir, "host.plist"))
        else:
            self.identity = identity.HostIdentity.generate()
        self.name = ("%s %s" % (o["name"], tag)).strip()[:60] if o["tag_names"] else o["name"]
        self.listener = None
        self.port = 0
        self.ann = None
        self.state = "starting"
        self.note = ""
        self.connections = 0
        self.came_from = []
        self.cache = None
        self.verify_asked = 0
        self.heard = 0
        self.user = ""
        self.paired = None

    def summary(self):
        t = self.t
        stats = t.stats.as_dict() if t else {}
        return {"tag": self.tag, "id": t.id if t else self.tag, "name": self.name, "port": self.port,
                "target": t.target() if t else "", "state": self.state, "note": self.note,
                "connections": self.connections, "from": self.came_from[-3:], "cache": self.cache,
                "verify_asked": self.verify_asked, "user": self.user, "paired": self.paired,
                "addresses": (self.ann.addresses + self.ann.addresses6) if self.ann else [],
                "sent": stats.get("sent", 0), "failed": stats.get("failed", 0),
                "error": stats.get("last_error", ""), "heard": stats.get("rx", 0), "heard_last": stats.get("rx_last", "")}


class Attempt:
    """kind: "announce" (lanes from transport ids), "listen" (a port, no
    announcement), "dial" (pair as the controller, no announcement)."""

    def __init__(self, lab, kind, ids, options):
        self.lab, self.kind, self.ids, self.options = lab, kind, list(ids), options
        self.id = time.strftime("%Y%m%d-%H%M%S")
        self.started = time.time()
        self.ended = None
        self.status = "starting"
        self.events = []
        self.lanes = []
        self.stop_flag = threading.Event()
        self.thread = None
        self.code = ""
        self.tries = 0
        self.pairings = []
        self.suspended = 0.0
        self.pin = None
        self.pin_event = threading.Event()
        self.verdict = None
        self.lock = threading.Lock()

    # -- events -------------------------------------------------------------------

    def event(self, kind, text, lane=None):
        with self.lock:
            self.events.append({"t": round(time.time() - self.started, 1), "kind": kind,
                                "lane": lane.tag if lane else "", "text": text})
            del self.events[:-400]
        self.lab.log("[%s%s] %s" % (self.kind, "/" + lane.tag if lane else "", text))

    def live(self):
        return self.status in ("starting", "announcing", "listening", "connected", "pairing", "dialling", "needs_pin")

    # -- start --------------------------------------------------------------------

    def _addresses(self):
        ctx, o = self.lab.ctx, self.options
        mode = o["addr"]
        if mode == "custom":
            return [a.strip() for a in o["custom_addr"].replace(",", " ").split() if a.strip()]
        if mode == "vpn":
            return [ctx.vpn_peer]
        if mode == "both":
            return ([ctx.ip] if ctx.ip else []) + [ctx.vpn_peer]
        if mode == "loopback":
            return ["127.0.0.1"]
        return [ctx.ip] if ctx.ip else [ctx.vpn_peer]

    def _lane_addresses(self, t, base):
        """(A, AAAA) for a lane. `match`: what fits the way it is sent."""
        if self.options["addr"] != "match" or t is None or not isinstance(t, transports.Udp):
            v6 = [self.lab.ctx.v6] if self.lab.ctx.v6 and self.options["shape"] == "dual" else []
            return base, v6
        ctx = self.lab.ctx
        wifi = [ctx.ip] if ctx.ip else []
        dests = [d[0] for d in t._destinations()]
        if t.spec["family"] == 6:
            return wifi, [d for d in dests if not d.startswith("ff")]
        if t.spec["dest"] == "loopback" or isinstance(t.spec["dest"], dict):
            return dests, []
        return wifi or base, []

    def start(self):
        o = self.options
        if self.kind == "dial":
            lane = Lane(self, None, "dial")
            self.lanes.append(lane)
            self.status = "dialling"
            self.lab.board.set("waiting", text="dial")
            self.thread = threading.Thread(target=self._dial, args=(lane,), daemon=True)
            self.thread.start()
            return
        addrs = self._addresses()
        fixed_port = int(o["port"] or 0)
        targets = [None] if self.kind == "listen" else self.ids
        for tid in targets:
            t = transports.build(tid, self.lab.ctx) if tid else None
            lane = Lane(self, t, transports.short(t) if t else "listen")
            if t:
                why = t.available()
                if why:
                    lane.state, lane.note = "skipped", why
                    self.lanes.append(lane)
                    continue
                try:
                    t.open()
                except OSError as e:
                    lane.state, lane.note = "failed", "cannot open: " + transports.err_text(e)
                    self.lanes.append(lane)
                    continue
            try:
                lane.listener = listen(fixed_port if len(targets) == 1 else 0)
            except OSError as e:
                lane.state, lane.note = "failed", str(e)
                if t:
                    t.close()
                self.lanes.append(lane)
                continue
            lane.port = lane.listener.getsockname()[1]
            label = "bs-%s.local" % lane.identity.identifier.lower().replace("-", "")[:10]
            a4, a6 = self._lane_addresses(t, addrs)
            lane.ann = mdns.Announcement(SERVICE, lane.identity.identifier, label, a4, lane.port,
                                         lane.identity.txt(lane.name), a6)
            lane.state = "announcing" if t else "listening"
            self.lanes.append(lane)
        running = [l for l in self.lanes if l.listener]
        skipped = [l for l in self.lanes if not l.listener]
        self.event("info", "%d way%s announcing as “%s …”, address %s, port per way; TTL %s s" % (
            len([l for l in running if l.t]), "" if len(running) == 1 else "s", o["name"],
            "fitting each way" if o["addr"] == "match" else ", ".join(addrs) or "none", o["ttl"]) if self.kind == "announce" else "listening on port %d" % (running[0].port if running else 0))
        for l in skipped:
            self.event("warn", "not started: %s" % l.note, l)
        if not running:
            self.status = "failed"
            self.ended = time.time()
            self.lab.finish(self)
            return
        self.lab.remember_live(self)
        if o["code_mode"] == "ahead":
            self._issue_code(None)
        else:
            self.lab.board.set("waiting", text="%d ways" % len(running) if self.kind == "announce" else "listen")
        self.status = "announcing" if self.kind == "announce" else "listening"
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        if self.kind == "announce":
            threading.Thread(target=self._cache_checks, daemon=True).start()

    # -- the loop -----------------------------------------------------------------

    def _send_all(self):
        o = self.options
        for lane in self.lanes:
            if lane.t and lane.listener and lane.state not in ("failed", "skipped"):
                lane.t.announce(lane.ann, o["shape"], int(o["ttl"]))

    def _loop(self):
        o = self.options
        due = 0.0
        rounds = 0
        try:
            while not self.stop_flag.is_set():
                now = time.time()
                if self.kind == "announce" and now >= due:
                    self._send_all()
                    rounds += 1
                    if rounds in (1, 5) or rounds % 30 == 0:
                        ok = sum(1 for l in self.lanes if l.t and l.t.stats.sent)
                        bad = [l.tag for l in self.lanes if l.t and l.t.stats.failed and not l.t.stats.sent]
                        self.event("send", "round %d: %d ways sending%s" % (
                            rounds, ok, "; refused: " + ", ".join(bad) if bad else ""))
                    fast = now - self.started < FAST_FOR
                    due = now + (FAST_EVERY if fast else max(1.0, float(o["interval"])))
                for lane in self.lanes:
                    if lane.t and lane.listener:
                        try:
                            for data, addr in lane.t.poll(lane.ann, o["shape"], 0.0) or []:
                                lane.heard += 1
                                if lane.heard <= 3:
                                    self.event("rx", "heard %s from %s" % (mdns.describe(data), addr[0]), lane)
                        except Exception as e:
                            lane.t.stats.fail("poll: %s" % e)
                listeners = [l.listener for l in self.lanes if l.listener]
                try:
                    ready = select.select(listeners, [], [], 0.2)[0] if listeners else []
                except (OSError, ValueError):   # a way was withdrawn meanwhile
                    time.sleep(0.05)
                    continue
                for sock in ready:
                    match = [l for l in self.lanes if l.listener is sock]
                    if not match:
                        continue
                    lane = match[0]
                    try:
                        conn, addr = sock.accept()
                    except OSError:
                        continue
                    lane.connections += 1
                    lane.came_from.append(addr[0])
                    lane.state = "connected"
                    self.status = "connected"
                    self.event("ok", "the device connected from %s: “%s” was tapped" % (addr[0], lane.name), lane)
                    self.lab.board.set("connected", text=lane.tag)
                    threading.Thread(target=self._session, args=(lane, conn), daemon=True).start()
        finally:
            self._close()

    def _cache_checks(self):
        """Resolves each lane's made-up host name, one at a time, while the
        loop keeps announcing: an answer means mDNSResponder took that lane's
        records (with its own question open, as Settings has one open)."""
        while not self.stop_flag.is_set():
            for lane in [l for l in self.lanes if l.t and l.listener and l.ann.addresses and not l.paired]:
                if self.stop_flag.is_set():
                    return
                if lane.cache and lane.cache["ok"] and time.time() - lane.cache["at"] < 20:
                    continue
                ok, detail = mdns.resolve(lane.ann.host, 1.5)
                was = lane.cache
                lane.cache = {"ok": ok, "detail": ("resolved to %s" % ", ".join(detail)) if ok else detail,
                              "at": time.time()}
                if ok and not (was and was["ok"]):
                    self.event("ok", "mDNSResponder took this way's announcement (resolves to %s)" %
                               ", ".join(detail), lane)
            self.stop_flag.wait(2.0)

    def _issue_code(self, lane):
        self.code = new_code()
        self.tries += 1
        self.lab.board.set("code", self.code, text=lane.tag if lane else "")
        self.event("code", "pairing code %s %s (try %d)" % (self.code[:3], self.code[3:], self.tries), lane)
        return self.code

    def _session(self, lane, conn):
        conn.setblocking(True)
        conn.settimeout(300)
        host = pairing.PairableHost(conn, lane.identity, lane.name, lambda line: self.event("pair", line, lane))

        def issue():
            lane.state = self.status = "pairing"
            if self.options["code_mode"] == "ahead" and self.code:
                return self.code
            return self._issue_code(lane)

        try:
            peer = host.accept(issue)
        except pairing.WrongCode:
            self.event("err", "wrong code typed on the device; the next try gets a new one", lane)
            self.lab.board.set("wrong")
            if self.options["code_mode"] == "ahead":
                time.sleep(2)
                self._issue_code(lane)
        except pairing.VerifyAsked as e:
            lane.verify_asked += 1
            self.event("err", str(e), lane)
        except (pairing.PairError, OSError, ValueError) as e:
            self.event("err", "connection ended: %s" % e, lane)
        else:
            self._paired(lane, peer)
        finally:
            try:
                conn.close()
            except OSError:
                pass
            if lane.state in ("connected", "pairing"):
                lane.state = "announcing" if lane.t else "listening"
                if self.live() and not self.stop_flag.is_set():
                    self.status = "announcing" if self.kind == "announce" else "listening"

    def _paired(self, lane, peer):
        rec = identity.record_xml(lane.identity, peer)
        d = self.lab.dir
        identity.write_private(os.path.join(d, "pairing.plist"), rec)
        identity.write_private(os.path.join(d, "pairing-remote-only.plist"), identity.remote_only_xml(lane.identity))
        identity.write_private(os.path.join(d, "pairings", "%s-%s.plist" % (
            self.id, lane.tag.replace(" ", "_").replace(":", "_"))), rec)
        lane.paired = {"way": lane.tag, "name": peer.name, "model": peer.model, "udid": peer.udid,
                       "after": round(time.time() - self.started, 1)}
        self.pairings.append(lane.paired)
        lane.state = "paired"
        self.event("ok", "PAIRED with %s (%s) through %s, %.1f s after the start; saved as pairings/%s-%s.plist" % (
            peer.name, peer.model, lane.tag, lane.paired["after"], self.id, lane.tag), lane)
        self.lab.board.set("paired", text=lane.tag)
        left = [l for l in self.lanes if l.listener and l is not lane and not l.paired]
        if self.kind != "announce" or not left:
            self.status = "paired"
            self.stop_flag.set()
            return
        # This way is done: withdraw its name, keep the others for the next tap.
        self._withdraw(lane)
        self.status = "announcing"
        self.event("info", "the other %d ways go on: try the next name" % len(left))

        def back():
            time.sleep(6)
            if self.live() and self.lab.board.state == "paired":
                self.lab.board.set("waiting", text="next way")

        threading.Thread(target=back, daemon=True).start()

    def _withdraw(self, lane):
        shape = self.options["shape"]
        for t in [l.t for l in self.lanes if l.t and l.t.opened]:
            for _ in range(2):
                try:
                    t.announce(lane.ann, shape, ttl=0)
                except Exception:
                    pass
        if lane.listener:
            try:
                lane.listener.close()
            except OSError:
                pass
            lane.listener = None

    # -- dial -----------------------------------------------------------------------

    def _dial(self, lane):
        lab, o = self.lab, self.options
        ctx = lab.ctx
        port = int(o["port"] or 49152)
        hosts = [h for h in dict.fromkeys([ctx.vpn_peer, "10.7.0.1", ctx.ip, "127.0.0.1"]) if h]
        c = controller.Controller(lane.identity, o["name"], lambda t: self.event("pair", t, lane))
        try:
            c.connect(hosts, port)
            salt, big_b = c.start()
            self.status = "needs_pin"
            lab.board.set("pin")
            self.event("code", "the device asks for a code: type the one it shows", lane)
            if not self.pin_event.wait(300) or self.stop_flag.is_set():
                raise controller.DialError("no code typed")
            self.status = "dialling"
            self._paired(lane, c.finish(self.pin, salt, big_b))
        except (controller.DialError, OSError, ValueError) as e:
            self.event("err", "dial: %s" % e, lane)
            lab.board.set("failed", text="dial")
        finally:
            c.close()
            if not self.pairings:
                self.status = "stopped"
            self.ended = time.time()
            lab.finish(self)

    # -- the end -------------------------------------------------------------------

    def _close(self):
        """Goodbyes: every lane's records, TTL 0, twice, through every
        transport this attempt opened (whichever of them got them in)."""
        shape = self.options["shape"]
        opened = [l.t for l in self.lanes if l.t and l.t.opened]
        anns = [l.ann for l in self.lanes if l.ann and l.t]
        for t in opened:
            for a in anns:
                for _ in range(2):
                    try:
                        t.announce(a, shape, ttl=0)
                    except Exception:
                        pass
        for l in self.lanes:
            if l.t:
                l.t.close()
            if l.listener:
                try:
                    l.listener.close()
                except OSError:
                    pass
        if anns:
            self.event("info", "goodbyes sent for %d names through %d ways" % (len(anns), len(opened)))
        self.lab.forget_live(self)
        if self.status != "paired":
            self.status = "stopped"
        self.ended = time.time()
        self.lab.finish(self)

    def stop(self):
        self.stop_flag.set()
        self.pin_event.set()
        if self.thread:
            self.thread.join(6)

    def summary(self):
        with self.lock:
            events = list(self.events[-80:])
        return {"id": self.id, "kind": self.kind, "status": self.status, "started": self.started,
                "ended": self.ended, "options": self.options, "code": self.code, "pairings": self.pairings,
                "suspended": round(self.suspended, 1), "needs_pin": self.status == "needs_pin",
                "verdict": self.verdict, "lanes": [l.summary() for l in self.lanes], "events": events}

    def live_records(self):
        return [{"ann": {"service": l.ann.service, "instance": l.ann.instance, "host": l.ann.host,
                         "addresses": l.ann.addresses, "port": l.ann.port, "txt": l.ann.txt},
                 "via": l.t.id} for l in self.lanes if l.ann and l.t]


def sweep(lab, records, shape="classic"):
    """Goodbyes for what an earlier start left announced (live.json): through
    the transports that announced it and through every other one that sends."""
    if not records:
        return 0
    anns = [mdns.Announcement(r["ann"]["service"], r["ann"]["instance"], r["ann"]["host"], r["ann"]["addresses"],
                              r["ann"]["port"], [tuple(kv) for kv in r["ann"]["txt"]]) for r in records]
    ids = [r["via"] for r in records] + [s["id"] for s in transports.specs(lab.ctx)]
    sent = 0
    for tid in dict.fromkeys(ids):
        try:
            t = transports.build(tid, lab.ctx)
            if t.available():
                continue
            t.open()
        except (OSError, KeyError):
            continue
        try:
            for a in anns:
                for _ in range(2):
                    if not t.announce(a, shape, ttl=0):
                        sent += 1
        finally:
            t.close()
    return sent


def load_live(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []
