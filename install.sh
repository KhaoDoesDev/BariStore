#!/bin/sh
# BariStore for a-Shell:
#   curl -fsSL https://raw.githubusercontent.com/barismd/BariStore/ashell/install.sh | sh
# Puts BariStore in Documents/.baristore/app and the `baristore` command in
# Documents/bin (a-Shell looks for commands there). Run it again to install
# the newest build; `baristore update` does the same from BariStore.
#
# a-Shell's `sh` without -c is dash, so a piped script runs as it is. No `exit`
# (it could close a-Shell's window), no `cd` (the terminal would stay in the
# folder it went to), no `python3 -c` (ios_system joins and splits a command's
# arguments again). The store is not started from here: it would read this
# pipe instead of the terminal.

DOCS="$HOME/Documents"
TARBALL="${BARISTORE_TARBALL:-https://codeload.github.com/barismd/BariStore/tar.gz/refs/heads/ashell}"
APP="$DOCS/.baristore/app"
WORK="$DOCS/.baristore/install"

ok=1
rm -rf "$WORK"
if ! mkdir -p "$WORK" "$DOCS/bin" 2>/dev/null; then
  echo "Cannot write in $DOCS."
  ok=0
fi
if [ "$ok" = 1 ]; then
  echo "Downloading BariStore..."
  curl -fsSL -o "$WORK/baristore.tar.gz" "$TARBALL" || { echo "The download failed: check the connection and run the line again."; ok=0; }
fi
if [ "$ok" = 1 ]; then
  tar -xzf "$WORK/baristore.tar.gz" -C "$WORK" || { echo "The download is damaged: run the line again."; ok=0; }
fi
SRC=""
if [ "$ok" = 1 ]; then
  for d in "$WORK"/*/baristore; do
    [ -f "$d/__init__.py" ] && [ -f "$d/command.py" ] && SRC="$d"
  done
  [ -n "$SRC" ] || { echo "The download holds no BariStore."; ok=0; }
fi
if [ "$ok" = 1 ]; then
  rm -rf "$APP.old"
  [ -d "$APP" ] && mv "$APP" "$APP.old"
  mkdir -p "$APP" && mv "$SRC" "$APP/baristore" && cp "$APP/baristore/command.py" "$DOCS/bin/baristore" && chmod 755 "$DOCS/bin/baristore" || ok=0
  if [ "$ok" = 1 ]; then
    rm -rf "$APP.old"
  else
    echo "Could not put BariStore in place."
    [ -d "$APP.old" ] && rm -rf "$APP" && mv "$APP.old" "$APP"
  fi
fi
rm -rf "$WORK"
if [ "$ok" = 1 ]; then
  # The pairing tool this branch held before (its pairing is taken over by BariStore at its first start).
  rm -rf "$DOCS/BariStore/pair.py" "$DOCS/BariStore/page.html" "$DOCS/BariStore/pairing"
  python3 "$DOCS/bin/baristore" --version
  echo "Installed. Type baristore and press Return to open the store."
fi
