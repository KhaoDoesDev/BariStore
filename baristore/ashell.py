"""What BariStore asks of a-Shell itself, through its own commands (Python's
subprocess runs them in a-Shell; read in holzschu/a-shell, 2026-11-30):

* `internalbrowser URL`: a-Shell's own web view, where the page lives. It
  must: a-Shell keeps running only while it is in front, or while media
  it plays plays (the pairing's Picture in Picture), and Safari would leave
  it in the background with nothing playing.
* `openurl URL`: UIApplication.open, for another app's URL scheme
  (livecontainer://, shortcuts://). a-Shell's web view loads every address
  itself and opens no other app, so the page cannot.
* `isForeground`: 0 while this window's scene is in front. After openurl,
  a-Shell going to the background is how BariStore knows the app opened."""

import os
import subprocess
import time


def is_ashell():
    """a-Shell names itself in TERM_PROGRAM (Util/CommandEnvironment.swift)."""
    return os.environ.get("TERM_PROGRAM") == "a-Shell"


def _run(args, timeout=10):
    """The command's exit status, or None outside a-Shell (tests, a
    computer). a-Shell's commands are no files on a PATH: they are run
    through subprocess by name, as `ifconfig` was on the device."""
    if not is_ashell():
        return None
    try:
        return subprocess.run(args, capture_output=True, timeout=timeout).returncode
    except (OSError, subprocess.SubprocessError):
        return None


def show_page(url):
    """Opens the page in a-Shell's own web view; whether it could."""
    return _run(["internalbrowser", url]) == 0


def in_front():
    """True or False, None when it cannot be told."""
    status = _run(["isForeground"])
    return None if status is None else status == 0


def open_url(url):
    """Hands `url` to iOS; whether the app it names opened (a-Shell left the
    front within three seconds)."""
    if _run(["openurl", url]) is None:
        return False
    for _ in range(12):
        time.sleep(0.25)
        if in_front() is False:
            return True
    return False
