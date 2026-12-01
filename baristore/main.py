"""The `baristore` command in a-Shell.

    baristore            open the store
    baristore refresh    refresh apps
    baristore update     update BariStore
    baristore log        print the log
    baristore --version

The store runs in the a-Shell window it was started in and shows its page
in that window's own web view (`internalbrowser`). Typed in that window
while it runs: Return quits, `log` prints the log. A `baristore` run in
another window (a Shortcut opens one when a command already runs) finds the
running store and shows its page there; `baristore refresh` asks it to
refresh. As Open Minis's supervisor did, the store makes its page's listener
again when iOS took it (web.py), and starts again into a new build after an
update, at the same address (the page reloads by itself)."""

import os
import queue
import socket
import sys
import textwrap
import threading
import time

from . import VERSION, ashell, held, state
from .log import line as log

UPDATED = 75        # main()'s answer when the store is to start again into a new build

USAGE = """baristore           open the store
baristore refresh   refresh apps
baristore update    update BariStore
baristore log       print the log
baristore --version"""

BOLD, DIM, GREEN, RED, CYAN = "1", "2", "32", "31", "36"
WIDTH = 34          # lines fit the smallest iPhone upright


def say(text=""):
    """A line for the terminal; never fails (a closed window)."""
    try:
        print(text, flush=True)
    except (OSError, ValueError):
        pass


def style(code, text):
    return "\x1b[%sm%s\x1b[0m" % (code, text)


def lines(text, how=None):
    for line in textwrap.wrap(text, WIDTH) or [""]:
        say(style(how, line) if how else line)


# What to set once, before the first start (README and the page say the
# same in more words).
CHECKLIST = [
    "Before you start:",
    "",
    "1. Developer Mode: On",
    "   Settings › Privacy & Security",
    "2. LocalDevVPN: Connect, on Wi-Fi",
    "3. Local Network: Allow",
    "   (when a-Shell asks)",
    "4. Keep a-Shell open while",
    "   BariStore works. Pairing, JIT",
    "   and LiveContainer installs",
    "   keep it running with a",
    "   Picture in Picture.",
]


def read_line():
    """A line typed in the window, None at the input's end."""
    try:
        line = sys.stdin.readline()
    except (OSError, ValueError, KeyboardInterrupt):
        return None
    return line if line else None


def first_start():
    """The checklist, the first time BariStore starts, until Return."""
    seen = state.path("welcomed")
    if os.path.exists(seen):
        return
    for i, line in enumerate(CHECKLIST):
        say(style(BOLD + ";" + CYAN, line) if i == 0 else line)
    say()
    say(style(BOLD, "Press Return to open the store."))
    read_line()
    try:
        state.write_private(seen, b"")
    except OSError:
        pass
    say()


def local_network_first():
    """Before the first pairing: pairing announces BariStore on the local
    network, which iOS lets a-Shell do only once the user allowed it, and
    asks that only while a-Shell is in front (rootshell's issue #10: "no
    route"). So, unpaired and on Wi-Fi, one mDNS question to this device's
    own Wi-Fi address makes iOS ask now; refused, the window says where to
    allow it and waits for Return."""
    from .pairing import flow, netinfo
    if flow.load_record() is not None:
        return
    wifi = (netinfo.discover().get("wifi") or {}).get("addr")
    if not wifi:
        return
    if _ask_local_network(wifi):
        return
    say(style(BOLD + ";" + CYAN, "Local Network"))
    lines("Pairing needs it: tap Allow when a-Shell asks. Not asked? Turn it on: Settings › Privacy & Security › "
          "Local Network › a-Shell.")
    say()
    say(style(BOLD, "Then press Return."))
    read_line()
    if _ask_local_network(wifi):
        log("pair: Local Network allowed")
    else:
        say(style(RED, "✗ Still off: pairing cannot work."))
    say()


def _ask_local_network(addr):
    from .pairing import mdns
    question = mdns.header(0, flags=0, questions=1) + mdns.name("_remotepairing._tcp.local") + b"\x00\x0c\x00\x01"
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.sendto(question, (addr, mdns.PORT))
        return True
    except OSError as e:
        log("pair: no Local Network access yet (%s)" % e)
        return False
    finally:
        s.close()


class Running:
    """Where the store answers: "<port> <key>" in ~/.baristore/running. A new
    start keeps both while the port is free, so a page left open finds the
    store again."""

    def __init__(self, port, key):
        self.port, self.key = port, key

    @classmethod
    def load(cls):
        parts = state.read_text("running").split()
        try:
            return cls(int(parts[0]), parts[1]) if len(parts) == 2 and len(parts[1]) == 32 else None
        except ValueError:
            return None

    def save(self):
        try:
            state.write_private(state.path("running"), "%d %s" % (self.port, self.key))
        except OSError:
            pass

    def url(self):
        return "http://127.0.0.1:%d/%s/" % (self.port, self.key)

    def ask(self, path, body=None, timeout=4):
        """A JSON answer of the running store, or None."""
        from . import http
        try:
            c = http.Client(timeout=timeout, fresh=True)
            r = c.post(self.url() + path, json=body) if body is not None else c.get(self.url() + path)
            return r.json() if r.ok else None
        except Exception:
            return None


def free_port(saved):
    def taken(p):
        # Bound as the page's server binds (SO_REUSEADDR): the last run's
        # closed connections on that port do not make it taken.
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", p))
            return False
        except OSError:
            return True
        finally:
            s.close()

    if saved and not taken(saved):
        return saved
    while True:
        p = 49200 + int.from_bytes(os.urandom(2), "big") % 12000
        if p != 62078 and not taken(p):
            return p


def show_page(url):
    if not ashell.show_page(url):
        say("Open this address in a browser:")
        say(url)


def main(argv, restarted=False, kept=None):
    os.makedirs(state.home(), exist_ok=True)
    command = argv[0] if argv else None
    if command in ("--version", "-V"):
        say("baristore %s" % VERSION)
        return 0
    if command == "log":
        from . import app, doctor
        say(doctor.report(app.App(), False))
        return 0
    if command not in (None, "refresh", "update"):
        say(USAGE)
        return 0
    running = Running.load()
    there = running if running and running.ask("api/ping") else None
    if command == "refresh":
        return refresh_there(there) if there else refresh()
    if command == "update":
        if there:
            say(style(BOLD, "BariStore is running:"))
            say("it updates itself now.")
            there.ask("api/action", {"action": "update"})
            show_page(there.url())
            return 0
        return update()
    if there and not restarted:
        say(style(BOLD, "BariStore is already running."))
        show_page(there.url())
        return 0
    return serve(running, restarted, {} if kept is None else kept)


def update():
    from . import update as updater
    try:
        version = updater.download_and_replace(lambda step: say(step))
    except RuntimeError as e:
        say(style(RED, "✗ %s" % e))
        return 1
    if version is None:
        say("BariStore %s is the newest." % VERSION)
    else:
        say(style(GREEN, "✓") + " " + style(BOLD, "Updated to %s." % version))
        say("Type baristore to open it.")
    return 0


class Shown:
    """What a task the window follows has shown: a line per step (a step with
    a percentage again only past another quarter), and its end."""

    def __init__(self):
        self.step, self.quarter = None, None

    def task(self, task):
        """Shows what is new in `task`; whether it ended."""
        if not task:
            return False
        if task.get("done"):
            error = task.get("error") or ""
            say("%s %s" % (style(GREEN, "✓") if not error else style(RED, "✗"), style(BOLD, "Refresh all")))
            lines(error or task.get("step") or "Done.")
            return True
        step = task.get("step") or ""
        key = "".join(c for c in step if not c.isdigit())
        quarter = task["progress"] // 25 if isinstance(task.get("progress"), int) else None
        if step and (key != self.step or (quarter or 0) > (self.quarter or 0)):
            lines(step, DIM)
            self.step, self.quarter = key, quarter
        return False


def refresh():
    """`baristore refresh` with no store running: Refresh all, without the
    page (the Refresh all Shortcut, docs/shortcut.md). A question it asks
    (a certificate to revoke, an App ID to reuse) needs the page: it is
    answered with Cancel."""
    from . import app
    log("baristore %s refreshing all apps, without the page" % VERSION)
    say(style(BOLD, "BariStore: Refresh all"))
    held.start()
    store = app.App()
    store.spawn("Refreshing all apps", None, lambda a: a.refresh_all())
    shown = Shown()
    while True:
        time.sleep(0.3)
        snapshot = store.snapshot()
        q = snapshot.get("question")
        if q:
            lines(q.get("title") or "A question", BOLD)
            lines("It needs BariStore's page: open BariStore and refresh there.")
            store.answer(q["id"], None)
        if shown.task(snapshot.get("task")):
            return 0 if not snapshot["task"].get("error") else 1


def refresh_there(r):
    """`baristore refresh` while a store runs: that store refreshes, and its
    steps show here as they come."""
    if (r.ask("api/ping") or {}).get("busy"):
        say(style(BOLD, "BariStore is busy with a task."))
        say("Refresh once it ends.")
        show_page(r.url())
        return 0
    say(style(BOLD, "BariStore: Refresh all"))
    if r.ask("api/action", {"action": "refresh_all"}, timeout=8) is None:
        say("BariStore did not answer.")
        return 1
    shown, lost, asked = Shown(), 0, False
    while True:
        time.sleep(0.5)
        snapshot = r.ask("api/state", timeout=8)
        if snapshot is None:
            lost += 1
            if lost == 10:
                say("BariStore stopped answering.")
                return 1
            continue
        lost = 0
        if snapshot.get("question") and not asked:
            asked = True
            lines(snapshot["question"].get("title") or "A question", BOLD)
            lines("Answer it on BariStore's page.")
            show_page(r.url())
        if shown.task(snapshot.get("task")):
            return 0


def read_lines(lines):
    """The window's lines into `lines`, then None at the input's end."""
    while True:
        line = read_line()
        lines.put(line)
        if line is None:
            return


def serve(saved, restarted, kept):
    """The store: serves the page until it is quit (Options › Quit, Return
    or Ctrl-C in its window) or updated (then main() answers UPDATED). The
    window's lines come from one reader kept across builds (launcher.py): a
    reader of the build before would take a Return meant for this one."""
    from . import app as app_mod
    from . import web
    if not restarted:
        say(style(BOLD, "BariStore %s" % VERSION))
        say()
        first_start()
        local_network_first()
    port = free_port(saved.port if saved else None)
    running = Running(port, saved.key if saved else os.urandom(16).hex())
    held.start()
    store = app_mod.App()
    events = queue.Queue()
    store.on_updated = lambda: events.put("updated")
    server = web.Web(store, port, running.key, lambda: events.put("quit"))
    try:
        server.start()
    except OSError as e:
        say("Cannot serve the page on port %d: %s" % (port, e))
        return 1
    running.save()
    threading.Thread(target=server.watch, daemon=True, name="watch").start()
    log("baristore %s %s on port %d" % (VERSION, "started again" if restarted else "starting", port))
    if not restarted:
        show_page(running.url())
        say(style(GREEN, "▶") + " " + style(BOLD, "BariStore runs in this window."))
        say(style(DIM, "Return here quits it; log"))
        say(style(DIM, "prints its log."))
    store.refresh_catalog()

    typed = kept.get("lines")
    if typed is None:
        typed = kept["lines"] = queue.Queue()
        threading.Thread(target=read_lines, args=(typed,), daemon=True, name="stdin").start()
    try:
        while True:
            try:
                event = events.get(timeout=0.3)
                break
            except queue.Empty:
                pass
            try:
                line = typed.get_nowait()
            except queue.Empty:
                continue
            # Return quits, "log" prints the log, anything else gets a hint;
            # at the input's end (no window: the store was started without
            # one) nothing quits.
            if line is None:
                continue
            word = line.strip()
            if word in ("", "q", "quit", "exit"):
                event = "quit"
                break
            if word in ("log", "baristore log"):
                from . import doctor
                say(doctor.report(store, False))
            else:
                lines("BariStore is running here: Return quits it, log prints its log.")
    except KeyboardInterrupt:
        event = "quit"
    server.stop()
    store._drop_session()
    held.stop()
    if event == "updated":
        say(style(GREEN, "✓") + " BariStore updated; starting it.")
        return UPDATED
    log("quit")
    try:
        os.remove(state.path("running"))
    except OSError:
        pass
    say("BariStore closed. Type baristore to open it again.")
    return 0
