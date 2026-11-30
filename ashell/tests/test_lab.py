"""The lab end to end on Linux: the pairing host against a mock device, the
transports against a stand-in for mDNSResponder on 127.0.0.1:5353, the server's
API and the live video through HTTP. Not a device: that is what the lab is for."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

os.environ["LAB_DATA"] = tempfile.mkdtemp(prefix="lab-test-")

from pairlab import attempt as attempt_mod  # noqa: E402
from pairlab import controller, core, display, hls, identity, mdns, netinfo, pairing, probe, server, transports  # noqa: E402
import mock_device  # noqa: E402


class FakeResponder(threading.Thread):
    """Answers questions sent to 127.0.0.1:5353 the way mDNSResponder answers a
    legacy unicast question, and remembers what else arrives."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", mdns.PORT))
        self.sock.settimeout(0.2)
        self.stop = False
        self.heard = []

    def run(self):
        while not self.stop:
            try:
                data, addr = self.sock.recvfrom(9000)
            except socket.timeout:
                continue
            except OSError:
                return
            flags, questions, _ = mdns.parse(data)
            if flags & 0x8000:
                self.heard.append(data)
                continue
            if questions:
                name = questions[0][0]
                reply = mdns.header(1, flags=0x8400) + mdns.record(name, mdns.PTR, mdns.name("x." + name), 120)
                self.sock.sendto(reply, addr)


def http(base, path, body=None, raw=False):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"X-Lab": "1"} if body is not None else {})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = r.read()
    return data if raw else json.loads(data)


class Mdns(unittest.TestCase):
    def test_announcement_shapes_parse(self):
        a = mdns.Announcement("_remotepairing-pairable-host._tcp.local", "ABC-123", "baristore-1a2b.local",
                              ["192.168.1.20"], 51234, [("name", "BariStore"), ("ver", "26")], ["fe80::1"])
        for shape in mdns.SHAPES:
            packets = a.packets(mdns.TTL, shape)
            records = [r for p in packets for r in mdns.parse(p)[2]]
            kinds = {r[2] for r in records}
            self.assertTrue({mdns.PTR, mdns.SRV, mdns.TXT, mdns.A} <= kinds, shape)
            self.assertTrue(all(r[4] == mdns.TTL for r in records))
            self.assertIn(mdns.AAAA, kinds, shape)
            self.assertTrue(all(r[4] == 0 for p in a.packets(0, shape) for r in mdns.parse(p)[2]))
        classic = mdns.parse(a.packets(mdns.TTL, "classic")[0])[2]
        self.assertEqual([r[3] for r in classic], [1, 0x8001, 0x8001, 0x8001, 0x8001])
        nocf = mdns.parse(a.packets(mdns.TTL, "nocf")[0])[2]
        self.assertTrue(all(r[3] == 1 for r in nocf))
        txt = [r for r in classic if r[2] == mdns.TXT][0][5]
        self.assertEqual(txt, b"\x0ename=BariStore\x06ver=26")
        split = mdns.parse(a.packets(mdns.TTL, "split")[0])[2]
        self.assertEqual(split[0][0], "an")
        self.assertTrue(all(r[0] == "ar" for r in split[1:]))

    def test_txt_keys_match_the_rust_host(self):
        ident = identity.HostIdentity.generate()
        keys = [k for k, _ in ident.txt("BariStore")]
        self.assertEqual(keys, ["name", "identifier", "authTag", "model", "flags", "ver", "minVer"])
        self.assertEqual(len(ident.auth_tag()), 6)

    def test_query_has_the_unicast_bit(self):
        flags, questions, _ = mdns.parse(mdns.query("_remotepairing._tcp.local", mdns.PTR, qu=True))
        self.assertEqual(questions, [("_remotepairing._tcp.local", mdns.PTR, 0x8001)])


class NetInfo(unittest.TestCase):
    IFCONFIG = ("lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384\n\tinet 127.0.0.1 netmask 0xff000000\n"
                "pdp_ip0: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1450\n"
                "\thwassist=703000<CSUM_PARTIAL,TSO_V4>\tinet 10.142.7.9 --> 10.142.7.9 netmask 0xffffffff\n"
                "utun4: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1500\n\tinet 10.7.0.0 --> 10.7.0.1 netmask 0xffffff00\n"
                "en0: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n\tether 1a:2b:3c:4d:5e:6f\n"
                "\tinet6 fe80::1c2b:3cff:fe4d:5e6f%en0 prefixlen 64 secured scopeid 0xb\n"
                "\tinet 192.168.1.20 netmask 0xffffff00 broadcast 192.168.1.255\n")

    def test_parse_and_pick(self):
        ifaces = netinfo.parse_ifconfig(self.IFCONFIG)
        self.assertEqual([i["name"] for i in ifaces], ["lo0", "pdp_ip0", "utun4", "en0"])
        orig = netinfo.run_ifconfig
        netinfo.run_ifconfig = lambda: (self.IFCONFIG, "test")
        try:
            info = netinfo.discover()
        finally:
            netinfo.run_ifconfig = orig
        self.assertEqual(info["wifi"]["addr"], "192.168.1.20")
        self.assertEqual(info["wifi"]["broadcast"], "192.168.1.255")
        self.assertEqual(info["vpn"], {"iface": "utun4", "addr": "10.7.0.0", "peer": "10.7.0.1"})
        self.assertEqual(info["v6"], "fe80::1c2b:3cff:fe4d:5e6f")

    def test_run_together_lines(self):
        text = "pdp_ip0: flags=8051<UP> mtu 1450\n\thwassist=7<A>utun0: flags=8051<UP> mtu 1380\n\tinet 10.7.0.0 --> 10.7.0.1 netmask 0xffffff00\n"
        names = [i["name"] for i in netinfo.parse_ifconfig(text)]
        self.assertEqual(names, ["pdp_ip0", "utun0"])


LOOP = {"wifi": {"iface": "lo", "addr": "127.0.0.1", "mask": "255.0.0.0", "broadcast": "127.255.255.255",
                 "ifindex": 1}, "vpn": None, "v6": None}


def wait(cond, what, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return
        time.sleep(0.05)
    raise AssertionError("timed out: " + what)


class Transports(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.responder = FakeResponder()
        cls.responder.start()
        cls.ctx = transports.Context(LOOP)

    @classmethod
    def tearDownClass(cls):
        cls.responder.stop = True

    def test_a_question_to_loopback_is_answered(self):
        t = transports.build("uni-lo", self.ctx)
        t.open()
        r = transports.empty_result(t)
        t.ask(r, 1.0)
        t.close()
        self.assertEqual(r["send"], "ok")
        self.assertGreaterEqual(r["replies"], 1)

    def test_unavailable_without_addresses(self):
        ctx = transports.Context({"wifi": None, "vpn": None, "v6": None})
        self.assertIn("Wi-Fi", transports.build("mc4", ctx).available())
        self.assertIn("IPv6", transports.build("mc6", ctx).available())
        self.assertIsNone(transports.build("uni-lo", ctx).available())

    def test_every_transport_can_be_checked_without_crashing(self):
        for tid in transports.all_ids(self.ctx):
            r = probe.probe_transport(transports.build(tid, self.ctx))
            self.assertIsInstance(r["send"], str, tid)

    def test_asked_and_unasked_are_told_apart(self):
        # mDNSResponder as the device may behave: it keeps an announcement only
        # while a question for it is open.
        heard = self.responder.heard
        orig = mdns.resolve

        def resolve(host, timeout=2.5, during=None):
            if during is None:
                return False, "no answer"
            before = len(heard)
            during()
            time.sleep(0.2)
            got = any(host in mdns.describe(p) for p in heard[before:])
            return (True, ["127.0.0.1"]) if got else (False, "no answer")

        mdns.resolve = resolve
        try:
            r = probe.probe_transport(transports.build("uni-lo", self.ctx))
        finally:
            mdns.resolve = orig
        self.assertEqual((r["send"], r["unasked"], r["asked"]), ("ok", False, True))
        self.assertTrue(probe.got_through(r))

    def test_errors_are_named(self):
        import errno
        self.assertIn(errno.errorcode[errno.EHOSTUNREACH], transports.err_text(OSError(errno.EHOSTUNREACH, "x")))


class Attempts(unittest.TestCase):
    def setUp(self):
        os.environ["LAB_DATA"] = tempfile.mkdtemp(prefix="lab-att-")
        self.responder = FakeResponder()
        self.responder.start()
        self.lab = core.Lab()
        self.lab.board.channels.update(say=False, terminal=False)
        self.lab.info = LOOP
        self.lab.ctx = transports.Context(LOOP)

    def tearDown(self):
        self.lab.stop()
        self.responder.stop = True
        self.responder.sock.close()

    def announced(self):
        """{name TXT: (ttl, port)} of what reached the responder."""
        out = {}
        for p in list(self.responder.heard):
            recs = mdns.parse(p)[2]
            txt = [r for r in recs if r[2] == mdns.TXT]
            srv = [r for r in recs if r[2] == mdns.SRV]
            if txt and srv:
                raw = txt[0][5]
                i, vals = 0, {}
                while i < len(raw):
                    n = raw[i]
                    k, _, v = raw[i + 1:i + 1 + n].decode().partition("=")
                    vals[k] = v
                    i += 1 + n
                out.setdefault(vals["name"], []).append((txt[0][4], int.from_bytes(srv[0][5][4:6], "big"),
                                                         vals["identifier"]))
        return out

    def test_two_ways_get_their_own_name_port_and_identity(self):
        a = self.lab.start("announce", ["uni-lo", "uni-wifi"], {"name": "BariStore"})
        self.assertEqual([l.state for l in a.lanes], ["announcing", "announcing"])
        ports = {l.port for l in a.lanes}
        ids = {l.identity.identifier for l in a.lanes}
        self.assertEqual((len(ports), len(ids)), (2, 2))
        wait(lambda: "BariStore uni-lo" in self.announced() and "BariStore uni-wifi" in self.announced(), "both names")
        got = self.announced()
        self.assertEqual(got["BariStore uni-lo"][0][:2], (120, a.lanes[0].port))
        self.assertEqual(got["BariStore uni-wifi"][0][:2], (120, a.lanes[1].port))
        with open(os.path.join(self.lab.dir, "live.json")) as f:
            self.assertEqual(len(json.load(f)), 2)

    def test_each_way_pairs_on_its_own_and_the_attempt_goes_on(self):
        a = self.lab.start("announce", ["uni-lo", "uni-wifi"], {})
        lo, wifi = a.lanes
        result = mock_device.pair("127.0.0.1", wifi.port, lambda: wait(lambda: a.code, "code") or a.code)
        self.assertEqual(result["identifier"], wifi.identity.identifier)
        wait(lambda: wifi.paired, "the first way paired")
        self.assertTrue(a.live())                      # the other way goes on
        self.assertEqual(a.status, "announcing")
        self.assertEqual(lo.state, "announcing")
        self.assertIsNone(wifi.listener)
        time.sleep(0.3)
        self.assertIn(0, {e[0] for e in self.announced()["BariStore uni-wifi"]})      # its goodbye
        self.assertNotIn(0, {e[0] for e in self.announced()["BariStore uni-lo"]})
        first_code = a.code
        mock_device.pair("127.0.0.1", lo.port, lambda: wait(lambda: a.code != first_code, "a new code") or a.code)
        wait(lambda: a.ended, "the end, nothing left to try")
        self.assertEqual([p["way"] for p in a.pairings], ["uni-wifi", "uni-lo"])
        self.assertEqual(len(os.listdir(os.path.join(self.lab.dir, "pairings"))), 2)
        import plistlib
        with open(os.path.join(self.lab.dir, "pairing.plist"), "rb") as f:
            self.assertEqual(plistlib.load(f)["identifier"], lo.identity.identifier)
        self.assertIn(0, {e[0] for e in self.announced()["BariStore uni-lo"]})
        self.assertFalse(os.path.exists(os.path.join(self.lab.dir, "live.json")))

    def test_addresses_fit_the_way(self):
        a = self.lab.start("announce", ["uni-lo", "uni-wifi", "bc-subnet"], {})
        self.assertEqual([l.ann.addresses for l in a.lanes], [["127.0.0.1"], ["127.0.0.1"], ["127.0.0.1"]])
        self.lab.info = dict(LOOP, wifi=dict(LOOP["wifi"], addr="192.168.1.127"))
        self.lab.ctx = transports.Context(self.lab.info)
        a = attempt_mod.Attempt(self.lab, "announce", [], self.lab.options({}))
        t4 = transports.build("uni-lo", self.lab.ctx)
        t6 = transports.Udp(self.lab.ctx, dict(id="x", title="", summary="", family=6, dest={"addr": "fe80::1", "scope": 1}))
        tw = transports.build("uni-wifi", self.lab.ctx)
        self.assertEqual(a._lane_addresses(t4, ["192.168.1.127"]), (["127.0.0.1"], []))
        self.assertEqual(a._lane_addresses(t6, ["192.168.1.127"]), (["192.168.1.127"], ["fe80::1"]))
        self.assertEqual(a._lane_addresses(tw, ["192.168.1.127"]), (["192.168.1.127"], []))
        a.options["addr"] = "wifi"
        self.assertEqual(a._lane_addresses(t4, ["192.168.1.127"]), (["192.168.1.127"], []))

    def test_a_way_marked_by_hand(self):
        a = self.lab.start("announce", ["uni-lo"], {})
        self.assertTrue(self.lab.mark_lane(a.id, "uni-lo", "no-reaction"))
        self.assertEqual(a.summary()["lanes"][0]["user"], "no-reaction")
        self.assertIn("MARKED no-reaction", self.lab.report())

    def test_a_new_attempt_never_reuses_an_identity(self):
        a = self.lab.start("announce", ["uni-lo"], {})
        first = a.lanes[0].identity.identifier
        b = self.lab.start("announce", ["uni-lo"], {})
        self.assertNotEqual(first, b.lanes[0].identity.identifier)
        self.assertEqual(a.status, "stopped")
        kept = self.lab.start("announce", ["uni-lo"], {"identity": "keep"})
        again = self.lab.start("announce", ["uni-lo"], {"identity": "keep"})
        self.assertEqual(kept.lanes[0].identity.identifier, again.lanes[0].identity.identifier)

    def test_pair_verify_is_reported(self):
        a = self.lab.start("announce", ["uni-lo"], {})
        lane = a.lanes[0]
        d = mock_device.Device("127.0.0.1", lane.port)
        d.send({"request": {"_0": {"handshake": {"_0": {"wireProtocolVersion": 26,
                                                        "hostOptions": {"attemptPairVerify": True}}}}}})
        wait(lambda: lane.verify_asked == 1, "pair-verify noted")
        d.close()
        self.assertTrue(any("pair-verify" in e["text"] for e in a.events))

    def test_wrong_code_then_a_new_one(self):
        a = self.lab.start("announce", ["uni-lo"], {})
        port = a.lanes[0].port
        d = mock_device.Device("127.0.0.1", port)
        d.start()
        wait(lambda: a.code, "code")
        self.assertIn("error", d.finish("000000" if a.code != "000000" else "111111"))
        d.close()
        mock_device.pair("127.0.0.1", port, lambda: wait(lambda: a.tries == 2, "second code") or a.code)
        wait(lambda: a.pairings, "paired")

    def test_code_ahead(self):
        a = self.lab.start("announce", ["uni-lo"], {"code_mode": "ahead"})
        self.assertEqual(self.lab.board.state, "code")
        mock_device.pair("127.0.0.1", a.lanes[0].port, lambda: a.code)
        wait(lambda: a.pairings, "paired")

    def test_listen_only(self):
        a = self.lab.start("listen", [], {})
        self.assertEqual(a.status, "listening")
        mock_device.pair("127.0.0.1", a.lanes[0].port, lambda: wait(lambda: a.code, "code") or a.code)
        wait(lambda: a.pairings, "paired")

    def test_leftovers_are_withdrawn_at_the_next_start(self):
        a = self.lab.start("announce", ["uni-lo"], {})
        name = a.lanes[0].name
        a.stop_flag.set()                  # as if a-Shell had been closed: no goodbye
        a.thread.join(5)
        with open(os.path.join(self.lab.dir, "live.json"), "w") as f:
            json.dump(a.live_records(), f)
        self.responder.heard.clear()
        core.Lab()                         # the next start
        self.assertIn(0, {e[0] for e in self.announced().get(name, [])})
        self.assertFalse(os.path.exists(os.path.join(self.lab.dir, "live.json")))

    def test_a_suspension_is_put_on_the_attempt(self):
        a = self.lab.start("announce", ["uni-lo"], {})
        self.lab.note_gap(23.0)
        self.assertEqual(a.suspended, 23.0)
        self.assertTrue(any("suspended" in e["text"] for e in a.events))

    def test_all_skips_what_the_check_saw_refused(self):
        self.lab.check = {"results": [{"id": "uni-wifi", "send": "EHOSTUNREACH (65) No route to host"}]}
        a = self.lab.start("all", [], {})
        tags = [l.tag for l in a.lanes]
        self.assertNotIn("uni-wifi", tags)
        self.assertIn("uni-lo", tags)
        self.assertNotIn("rawip", tags)


class Dial(unittest.TestCase):
    """The other way round: our controller against a device's side (PairableHost
    is the accessory, which is what the device is here)."""

    def device(self, code):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        ident = identity.HostIdentity.generate()

        def serve():
            conn, _ = srv.accept()
            try:
                pairing.PairableHost(conn, ident, "Test iPhone").accept(lambda: code)
            except Exception:
                pass
            conn.close()

        threading.Thread(target=serve, daemon=True).start()
        return srv, ident

    def test_controller_pairs_with_an_accessory(self):
        srv, ident = self.device("246810")
        mine = identity.HostIdentity.generate()
        c = controller.Controller(mine, "Lab", lambda t: None)
        c.connect(["127.0.0.1"], srv.getsockname()[1])
        salt, b = c.start()
        peer = c.finish("246810", salt, b)
        self.assertEqual(peer.name, "Test iPhone")
        self.assertEqual(peer.identifier, ident.identifier)
        self.assertEqual(peer.public_key, ident.public_key())

    def test_wrong_code(self):
        srv, _ = self.device("246810")
        c = controller.Controller(identity.HostIdentity.generate(), "Lab", lambda t: None)
        c.connect(["127.0.0.1"], srv.getsockname()[1])
        salt, b = c.start()
        with self.assertRaises(controller.DialError):
            c.finish("000000", salt, b)

    def test_a_dial_run_waits_for_the_code_and_pairs(self):
        os.environ["LAB_DATA"] = tempfile.mkdtemp(prefix="lab-dial-")
        lab = core.Lab()
        lab.board.channels.update(say=False, terminal=False)
        lab.info = LOOP
        lab.ctx = transports.Context(LOOP)
        srv, _ = self.device("135790")
        run = lab.start("dial", [], {"port": srv.getsockname()[1]})
        end = time.time() + 15
        while time.time() < end and run.status != "needs_pin":
            time.sleep(0.05)
        self.assertEqual(run.status, "needs_pin")
        self.assertEqual(lab.board.state, "pin")
        self.assertTrue(lab.submit_pin("135790"))
        end = time.time() + 15
        while time.time() < end and not run.pairings:
            time.sleep(0.05)
        self.assertEqual(run.pairings[0]["name"], "Test iPhone")

    def test_diag_device_services_reads_a_handshake(self):
        srv, _ = self.device("111111")
        from pairlab import diag
        ctx = transports.Context({"wifi": {"iface": "lo", "addr": "127.0.0.1", "mask": "255.0.0.0",
                                           "broadcast": "127.255.255.255", "ifindex": 1}, "vpn": None, "v6": None})
        out = diag.device_services(ctx, ports=(srv.getsockname()[1],))
        loop = [r for r in out["results"] if r["host"] == "127.0.0.1"][0]
        self.assertTrue(loop.get("answered"), loop)
        self.assertIn("allowsPairSetup", loop["result"])


class Catalogue(unittest.TestCase):
    def test_follows_the_devices_addresses(self):
        info = {"wifi": {"iface": "en0", "addr": "192.168.1.127", "mask": "255.255.255.0",
                         "broadcast": "192.168.1.255", "ifindex": 16},
                "vpn": {"iface": "utun3", "addr": "10.7.1.1", "peer": "10.7.1.1"}, "v6": "fe80::1",
                "inets": [("pdp_ip0", "10.158.20.15"), ("ipsec0", "192.0.0.6"), ("en0", "192.168.1.127"),
                          ("utun3", "10.7.1.1")],
                "inet6s": [("en0", "fe80::1%en0"), ("en0", "2a02:e0:b70f::99b"), ("pdp_ip0", "2a00:1880::298a")]}
        ctx = transports.Context(info)
        ids = transports.all_ids(ctx)
        for want in ("uni4:pdp_ip0:10.158.20.15", "uni4:ipsec0:192.0.0.6", "vpn-self:10.7.1.1",
                     "uni6:en0:2a02:e0:b70f::99b", "uni6:pdp_ip0:2a00:1880::298a", "uni6-lo", "mc4-pktinfo",
                     "bc-subnet-connect", "bc-limited-boundif"):
            self.assertIn(want, ids)
        self.assertNotIn("uni4:en0:192.168.1.127", ids)
        self.assertEqual(ctx.vpn_peer, "10.7.0.1")
        self.assertEqual(transports.short(transports.build("uni4:pdp_ip0:10.158.20.15", ctx)), "u4 pdp_ip0")

    def test_netinfo_finds_a_tunnel_at_10_7_1_1(self):
        text = ("utun3: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1500\n\tinet 10.7.1.1 --> 10.7.1.2 netmask 0xffffff00\n"
                "en0: flags=8863<UP,BROADCAST> mtu 1500\n\tinet 192.168.1.127 netmask 0xffffff00 broadcast 192.168.1.255\n")
        orig = netinfo.run_ifconfig
        netinfo.run_ifconfig = lambda: (text, "test")
        try:
            info = netinfo.discover()
        finally:
            netinfo.run_ifconfig = orig
        self.assertEqual(info["vpn"], {"iface": "utun3", "addr": "10.7.1.1", "peer": "10.7.1.2"})
        self.assertEqual(transports.Context(info).vpn_peer, "10.7.1.2")


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["LAB_DATA"] = tempfile.mkdtemp(prefix="lab-srv-")
        cls.lab = core.Lab()
        cls.lab.board.channels.update(say=False, terminal=False)
        cls.lab.info = LOOP
        cls.lab.ctx = transports.Context(LOOP)
        cls.srv = server.Server(cls.lab, 0)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.srv.port

    @classmethod
    def tearDownClass(cls):
        cls.lab.stop()
        cls.srv.shutdown()

    def test_page_state_and_guard(self):
        self.assertIn(b"BariStore Pairing Lab", http(self.base, "/", raw=True))
        s = http(self.base, "/api/state")
        self.assertIn("uni-lo", [m["id"] for m in s["methods"]])
        req = urllib.request.Request(self.base + "/api/stop", data=b"{}")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 403)

    def test_start_pair_report_and_copy(self):
        http(self.base, "/api/start", {"kind": "announce", "ids": ["uni-lo"], "options": {"code_mode": "ahead"}})
        s = http(self.base, "/api/state")
        lane = s["attempt"]["lanes"][0]
        mock_device.pair("127.0.0.1", lane["port"], lambda: s["board"]["code"])
        wait(lambda: http(self.base, "/api/state")["has_pairing"], "pairing saved")
        self.assertIn(b"peer_name", http(self.base, "/api/pairing.plist", raw=True))
        report = http(self.base, "/api/report.txt", raw=True).decode()
        self.assertIn("uni-lo", report)
        self.assertIn("PAIRED", report)
        r = http(self.base, "/api/copy", {"what": "report"})
        self.assertTrue(os.path.exists(r["file"]))
        self.assertGreater(r["chars"], 100)

    def test_alive_and_display(self):
        http(self.base, "/api/alive", {"audio": True, "pip": "picture-in-picture", "visible": False})
        http(self.base, "/api/display", {"pip_mode": "off", "channels": {"say": False}})
        s = http(self.base, "/api/state")
        self.assertEqual((s["page"]["audio"], s["board"]["pip_mode"]), (True, "off"))
        http(self.base, "/api/test-code", {})
        self.assertEqual(http(self.base, "/api/state")["board"]["state"], "code")

    def test_check_runs_in_the_background(self):
        self.assertTrue(http(self.base, "/api/check", {})["ok"])
        wait(lambda: not http(self.base, "/api/state")["checking"], "check done", 120)
        s = http(self.base, "/api/state")
        self.assertEqual([r["id"] for r in s["check"]["results"]], transports.all_ids(self.lab.ctx))
        self.assertEqual(set(s["check"]["diag"]), {"vpn", "device", "rx"})

    def test_live_video_over_http(self):
        self.lab.pip.stream = hls.Stream(self.lab.board.pip_lines)
        self.lab.pip.stream.start()
        try:
            playlist = http(self.base, "/pip/live.m3u8", raw=True).decode()
            seg = [l for l in playlist.splitlines() if l.endswith(".ts")][0]
            data = http(self.base, "/pip/" + seg, raw=True)
            self.assertTrue(all(data[i] == 0x47 for i in range(0, len(data), 188)))
            self.assertEqual(self.lab.pip.counts["segment"], 1)
        finally:
            self.lab.pip.stop()


@unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"), "no ffmpeg")
class Video(unittest.TestCase):
    def test_ffmpeg_decodes_the_live_stream(self):
        board = display.Board(lambda line: None)
        board.channels.update(say=False, terminal=False)
        stream = hls.Stream(board.pip_lines)
        stream.start()
        try:
            board.set("code", "482915")
            deadline = time.time() + 5
            while time.time() < deadline and not any(b"" for b in []):
                time.sleep(0.6)
                with stream.lock:
                    keys = sorted(stream.segments)
                if keys[-1] >= 8:
                    break
            with stream.lock:
                ts = b"".join(stream.segments[k] for k in sorted(stream.segments))
            path = os.path.join(os.environ["LAB_DATA"], "live.ts")
            with open(path, "wb") as f:
                f.write(ts)
            probe = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                             "stream=codec_name,profile,width,height,codec_type", "-of", "csv=p=0", path],
                                            text=True)
            self.assertIn("h264,Constrained Baseline,video,320,176", probe)
            self.assertIn("aac", probe)
            errors = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "null", "-"], capture_output=True,
                                    text=True).stderr
            self.assertEqual(errors.strip(), "")
            # The last frame shows the code: bright pixels in the middle band.
            png = os.path.join(os.environ["LAB_DATA"], "last.png")
            subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.3", "-i", path, "-frames:v", "1",
                                   "-update", "1", png])
            from PIL import Image
            im = Image.open(png).convert("L")
            middle = [im.getpixel((x, y)) for x in range(0, 320, 2) for y in range(60, 116)]
            self.assertGreater(sum(1 for p in middle if p > 200), 300)
        finally:
            stream.stop()


if __name__ == "__main__":
    unittest.main()
