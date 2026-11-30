"""The pairing package on Linux: the protocol against the Rust program's own
code (an oracle binary built from main's src/srp.rs, src/siphash.rs and
src/pairing/opack.rs: set ORACLE to it, else those tests skip), RFC vectors,
and a whole pairing: the announcement through the ways to a stand-in for
mDNSResponder on 127.0.0.1:5353, a mock device (tests/mock_device.py) tapping
it, the code, M1-M6, the pairing file, the goodbyes.

    python3 -I tests/test_pairing.py"""

import os
import plistlib
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

from pairing import announcer, crypto, identity, mdns, opack, siphash, srp, tlv8, ways  # noqa: E402
import mock_device  # noqa: E402

ORACLE = os.environ.get("ORACLE")
LOOP = {"wifi": {"iface": "lo", "addr": "127.0.0.1", "mask": "255.0.0.0", "broadcast": "127.255.255.255",
                 "ifindex": 1}, "vpn": None, "v6": None, "inets": [], "inet6s": []}


def oracle(*args):
    return subprocess.check_output([ORACLE, *args], text=True).split()


def wait(cond, what, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return
        time.sleep(0.05)
    raise AssertionError("timed out: " + what)


class Responder(threading.Thread):
    """Gets what is sent to 127.0.0.1:5353, as mDNSResponder does."""

    def __init__(self):
        super().__init__(daemon=True)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("", mdns.PORT))
        self.sock.settimeout(0.2)
        self.heard = []
        self.stop = False

    def run(self):
        while not self.stop:
            try:
                self.heard.append(self.sock.recvfrom(9000)[0])
            except socket.timeout:
                continue
            except OSError:
                return

    def ttls(self, name):
        out = set()
        for p in list(self.heard):
            recs = mdns.parse(p)[2]
            if any(r[2] == mdns.TXT and ("name=%s" % name).encode() in r[5] for r in recs):
                out.add(recs[0][4])
        return out


class Protocol(unittest.TestCase):
    def test_tlv8(self):
        long = bytes([7]) * 600
        data = tlv8.encode([(tlv8.STATE, b"\x01"), (tlv8.PUBLIC_KEY, long), (tlv8.ERROR, b"")])
        self.assertEqual(len(data), 3 + (2 + 255) * 2 + (2 + 90) + 2)
        self.assertEqual(tlv8.decode(data)[tlv8.PUBLIC_KEY], long)

    def test_opack(self):
        value = {"altIRK": bytes(16), "name": "BariStore", "count": 300, "small": 3, "flag": True, "long": "x" * 40}
        self.assertEqual(opack.decode(opack.encode(value)), value)
        ref = bytes([0xE2, 0x44]) + b"name" + bytes([0x46]) + b"iPhone" + bytes([0x45]) + b"model" + bytes([0xA1])
        self.assertEqual(opack.decode(ref), {"name": "iPhone", "model": "iPhone"})

    def test_siphash_vector(self):
        self.assertEqual(siphash.siphash24(bytes(range(16)), bytes(range(15))), 0xA129CA6149BE45E5)

    def test_srp_both_sides_agree(self):
        salt = os.urandom(16)
        x = srp.x_with_user(salt, b"Pair-Setup", b"123456")
        server, client = srp.Server(b"Pair-Setup", salt, x), srp.Client()
        mine = client.process(b"Pair-Setup", salt, server.public(), x)
        self.assertEqual(mine.client_proof, server.process(client.public()).client_proof)

    def test_chacha_and_ed25519_vectors(self):
        key, nonce = bytes(range(0x80, 0xA0)), bytes.fromhex("070000004041424344454647")
        aad = bytes.fromhex("50515253c0c1c2c3c4c5c6c7")
        plain = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, "
                 b"sunscreen would be it.")
        self.assertEqual(crypto.pure_chacha_encrypt(key, nonce, plain, aad)[-16:].hex(), "1ae10b594f09e26a7e902ecbd0600691")
        seed = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
        self.assertEqual(crypto.pure_ed25519_public(seed).hex(),
                         "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        self.assertEqual(crypto.pure_ed25519_sign(seed, b"hello"), crypto.ed25519_sign(seed, b"hello"))

    @unittest.skipUnless(ORACLE, "no oracle")
    def test_against_the_rust_code(self):
        salt = os.urandom(16)
        x = srp.x_with_user(salt, b"Pair-Setup", b"04217")
        server = srp.Server(b"Pair-Setup", salt, x)
        a_hex, m1_hex = oracle("client", salt.hex(), server.public().hex(), "04217")
        self.assertEqual(server.process(bytes.fromhex(a_hex)).client_proof.hex(), m1_hex)
        key = bytes(range(16))
        self.assertEqual("%016x" % siphash.siphash24(key, b"01234567"), oracle("siphash", key.hex(), "01234567")[0])
        value = {"altIRK": bytes([7]) * 16, "btAddr": "11:22:33:44:55:66", "count": 300, "small": 3,
                 "flag": True, "long": "x" * 40}
        self.assertEqual(opack.encode(value), bytes.fromhex(oracle("opack")[0]))

    def test_txt_keys(self):
        ident = identity.HostIdentity.generate()
        self.assertEqual([k for k, _ in ident.txt("BariStore")],
                         ["name", "identifier", "authTag", "model", "flags", "ver", "minVer"])


class Pairing(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.responder = Responder()
        self.responder.start()
        self.states = []
        self.a = announcer.Announcer(self.dir, "BariStore", ("uni-wifi", "bc-subnet", "uni6"), net_info=LOOP,
                                     on_state=lambda s, t: self.states.append((s, t)))

    def tearDown(self):
        self.a.stop()
        self.responder.stop = True
        self.responder.sock.close()

    def test_announce_tap_pair(self):
        self.assertTrue(self.a.start())
        self.assertEqual([w.id for w in self.a.ways], ["uni-wifi", "bc-subnet"])   # no IPv6 here
        wait(lambda: 120 in self.responder.ttls("BariStore"), "the announcement")
        port = self.a.ann.port
        result = mock_device.pair("127.0.0.1", port, lambda: wait(lambda: self.a.code, "the code") or self.a.code)
        self.assertEqual(result["identifier"], self.a.identity.identifier)
        wait(lambda: self.a.state == "paired", "paired")
        self.a.wait(5)
        with open(os.path.join(self.dir, "pairing.plist"), "rb") as f:
            rec = plistlib.load(f)
        self.assertEqual((rec["identifier"], rec["peer_name"]), (self.a.identity.identifier, "Test iPhone"))
        time.sleep(0.3)
        self.assertIn(0, self.responder.ttls("BariStore"))                            # the goodbye
        self.assertFalse(os.path.exists(os.path.join(self.dir, "live.json")))
        self.assertEqual([s for s, _ in self.states], ["announcing", "connected", "code", "paired"])

    def test_wrong_code_then_a_new_one(self):
        self.a.start()
        d = mock_device.Device("127.0.0.1", self.a.ann.port)
        d.start()
        wait(lambda: self.a.code, "the code")
        self.assertIn("error", d.finish("000000" if self.a.code != "000000" else "111111"))
        d.close()
        mock_device.pair("127.0.0.1", self.a.ann.port, lambda: wait(lambda: self.a.tries == 2, "2nd") or self.a.code)
        wait(lambda: self.a.state == "paired", "paired")

    def test_every_pairing_has_a_new_identity(self):
        self.a.start()
        first = self.a.identity.identifier
        self.a.stop()
        b = announcer.Announcer(self.dir, net_info=LOOP)
        b.start()
        self.assertNotEqual(first, b.identity.identifier)
        b.stop()

    def test_a_name_left_announced_is_withdrawn_at_the_next_start(self):
        self.a.start()
        self.a.stop_flag.set()                  # as if a-Shell had been closed
        self.a.thread.join(5)
        self.a._remember()                      # its live.json stays
        self.responder.heard.clear()
        b = announcer.Announcer(self.dir, "Other", net_info=LOOP)
        b.sweep()
        self.assertIn(0, self.responder.ttls("BariStore"))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "live.json")))

    def test_no_wifi(self):
        a = announcer.Announcer(self.dir, net_info={"wifi": None})
        self.assertFalse(a.start())
        self.assertEqual(a.state, "failed")


class Ways(unittest.TestCase):
    def test_destinations(self):
        info = {"wifi": {"iface": "en0", "addr": "192.168.1.127", "broadcast": "192.168.1.255", "ifindex": 16},
                "v6": "fe80::1", "inet6s": [("en0", "fe80::1%en0"), ("en0", "2a02::99b"), ("pdp_ip0", "2a00::1")]}
        net = ways.Net(info)
        d = {w: ways.Way(net, w).destinations() for w in ways.WAYS}
        self.assertEqual(d["uni-wifi"], [("192.168.1.127", 5353)])
        self.assertEqual(d["bc-subnet"], [("192.168.1.255", 5353)])
        self.assertEqual(d["uni6"], [("fe80::1", 5353, 0, 16)])
        self.assertEqual(d["uni6-global"], [("2a02::99b", 5353, 0, 0)])


if __name__ == "__main__":
    unittest.main()
