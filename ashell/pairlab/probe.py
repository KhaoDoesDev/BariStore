"""Check: what each transport does on this device, without the device's help.

For every transport, three questions:

* send: does iOS let the datagram go (or refuse it, EHOSTUNREACH for
  multicast without Apple's entitlement)?
* answer: does mDNSResponder answer a question sent this way (so a datagram
  sent this way reaches it)?
* cache: does mDNSResponder take an announcement sent this way into its
  cache? Asked twice, because it may only take an unsolicited response that
  did not come as a multicast while one of its own questions is open:
  - unasked: announce a made-up host, then resolve it;
  - asked: start resolving a made-up host (mDNSResponder now has a question
    open, as it has while Settings' Developer Mode page looks for hosts),
    announce it meanwhile, see whether the resolve returns.
  Settings lists a host while its page is open, so "asked" is what matters
  for an entry to appear; "unasked" says whether it is there before.

The made-up hosts belong to a service type of their own and are withdrawn
(TTL 0) at once: nothing of them shows in Settings."""

import os
import time

from . import mdns, transports
from .dnssd import DnsSd


def _announce_host(t, label, ttl):
    a = mdns.Announcement("_baristore-probe._tcp.local", "probe-" + label.split(".")[0][3:], label,
                          [t.ctx.ip or "192.0.2.1"], 9, [("p", "1")])
    t.announce(a, "classic", ttl=ttl)
    return a


def probe_transport(t):
    result = transports.empty_result(t)
    why = t.available()
    if why:
        result["send"] = "n/a: " + why
        return result
    if isinstance(t, DnsSd):
        try:
            t.ask(result)
        finally:
            t.close()
        return result
    try:
        t.open()
    except OSError as e:
        result["send"] = "open failed: " + transports.err_text(e)
        return result
    try:
        t.ask(result)
        if result["send"] != "ok" or not isinstance(t, transports.Udp):
            return result
        # unasked: announce, then resolve
        label = "bp-%s.local" % os.urandom(4).hex()
        a = _announce_host(t, label, 120)
        _announce_host(t, label, 120)
        time.sleep(0.3)
        ok, detail = mdns.resolve(label, 1.5)
        result["unasked"] = ok
        t.announce(a, "classic", ttl=0)
        # asked: resolve, and announce while the question is open
        label2 = "bq-%s.local" % os.urandom(4).hex()
        holder = {}

        def during():
            holder["a"] = _announce_host(t, label2, 120)

        ok2, detail2 = mdns.resolve(label2, 2.5, during=during)
        result["asked"] = ok2
        if "a" in holder:
            t.announce(holder["a"], "classic", ttl=0)
        result["cache"] = "unasked: %s; asked: %s" % (
            ("resolved " + ", ".join(detail)) if ok else detail, ("resolved " + ", ".join(detail2)) if ok2 else detail2)
        return result
    finally:
        t.close()


def got_through(r):
    """Worth an attempt: mDNSResponder answered, or took the announcement."""
    return bool(r and r.get("send") == "ok" and (r.get("replies") or r.get("asked") or r.get("unasked")))
