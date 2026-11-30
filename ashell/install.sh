#!/bin/sh
# BariStore pairing for a-Shell:
#   curl -fsSL https://raw.githubusercontent.com/barismd/BariStore/ashell/ashell/install.sh | sh
# Downloads into Documents/BariStore and starts pair.py. Run it again to update.
# a-Shell's `sh` without -c is dash, so a piped script runs as it is. No `exit`
# (it could close a-Shell's window) and no `cd`: the shell's own directory
# would stay in BariStore after the script (owner, 2026-11-30).

BASE="${LAB_BASE:-https://raw.githubusercontent.com/barismd/BariStore/ashell/ashell}"
FILES="pair.py page.html pairing/__init__.py pairing/tlv8.py pairing/opack.py pairing/siphash.py
pairing/crypto.py pairing/srp.py pairing/identity.py pairing/host.py pairing/mdns.py pairing/netinfo.py
pairing/ways.py pairing/announcer.py"

# $HOME is a-Shell's app container, which cannot be written; Documents can.
DIR=""
for base in "$LAB_DIR" "$HOME/Documents" "$PWD"; do
  [ -n "$base" ] || continue
  if [ -z "$DIR" ] && mkdir -p "$base/BariStore/pairing" "$base/BariStore/data" 2>/dev/null; then
    DIR="$base/BariStore"
  fi
done

ok=1
if [ -z "$DIR" ]; then
  echo "No writable folder: cd Documents and run the line again."
  ok=0
fi
for f in $FILES; do
  [ "$ok" = 1 ] || break
  curl -fsSL -o "$DIR/$f" "$BASE/$f" || { echo "could not download $f"; ok=0; }
done
if [ "$ok" = 1 ]; then
  echo "Installed in $DIR. Next time: python3 $DIR/pair.py"
  [ -n "$LAB_NO_RUN" ] || python3 "$DIR/pair.py" < /dev/null
fi
