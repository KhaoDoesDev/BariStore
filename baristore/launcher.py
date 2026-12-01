"""Runs `baristore`, and again into a new build after an update (main.main
answers UPDATED): the old modules are let go and the new files imported, in
the same Python, as a-Shell runs one command per window. `kept` goes from one
build to the next (what reads the window's lines: one reader, not one per
build)."""

import sys


def run(argv):
    restarted, kept = False, {}
    while True:
        for name in [m for m in sys.modules if m == "baristore" or m.startswith("baristore.")]:
            del sys.modules[name]
        from baristore import main
        code = main.main(argv, restarted, kept)
        if code != main.UPDATED:
            return code
        restarted = True
