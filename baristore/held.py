"""iOS suspends a-Shell in the background (when nothing it plays keeps it
running: only pairing has its Picture in Picture) and takes its sockets,
the tunnel to the device too. BariStore notices afterwards: a ticker whose
second took 5 s or more (the wall clock goes on while a-Shell is stopped).
The log, the page (once) and the error of a task that failed meanwhile say
why."""

import threading
import time

from .log import line as log

WHY = ("iOS stops a-Shell when it is not in front: keep a-Shell open while BariStore works (switch to another app "
       "only once a task is done).")


class Hold:
    def __init__(self, number, secs, at):
        self.number, self.secs, self.at = number, secs, at     # at: when it ended (wall time)

    def json(self):
        return {"number": self.number, "secs": self.secs, "at": int(self.at * 1000)}


_last = None
_lock = threading.Lock()
_stop = threading.Event()
_started = False


def start():
    global _started
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_tick, daemon=True, name="held").start()


def stop():
    """Ends the ticker (the store quits or starts again into a new build)."""
    _stop.set()


def _tick():
    global _last
    before = time.time()
    count = 0
    while not _stop.wait(1):
        now = time.time()
        gap = now - before - 1
        before = now
        if gap >= 5:
            count += 1
            with _lock:
                _last = Hold(count, int(gap + 0.5), now)
            log("held: iOS stopped a-Shell for %d s" % int(gap + 0.5))


def last():
    with _lock:
        return _last
