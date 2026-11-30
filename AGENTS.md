# AGENTS.md: BariStore for a-Shell (branch `ashell`)

## Goal

BariStore (an app store for iPhone/iPad that signs and installs apps with a
free Apple ID, one device, no computer) for **a-Shell** (holzschu/a-shell, App
Store). rootshell, where BariStore 1.2.x runs, had its WebAssembly runtime
removed by its developer in a version not yet released (owner, 2026-11-29), so
the app may leave the App Store; a-Shell is the fallback platform.

This branch holds only what is a-Shell's: today the **pairing**, which works on
the device (§ Pairing). The a-Shell build of the rest of BariStore is to be
written here, in a new session (owner, 2026-11-30). Everything BariStore does
and why (Apple sign-in, anisette, App IDs, signing, installing, refresh, JIT,
the store, the page) is on `main`, in Rust, with its decisions in main's
AGENTS.md: read it with `git show main:AGENTS.md` and the code with
`git show main:src/<file>`. Read it as behaviour to port, not as code to run.

## Decisions (owner)

- **Python** (a-Shell's Python 3.13). Read in holzschu/a-shell (BSD-3,
  2026-11-29): the only runtimes in a-Shell with BSD sockets are Python and
  Node (full a-Shell only, jitless V8); its WebAssembly (`wasm`, `wasm3`,
  `wasmkit`) has no sockets, so main's Rust/wasm program cannot run there; Lua,
  JavaScriptCore and Perl have no sockets or no crypto. Python has every socket
  option, threads, `http.server`, `ssl`, `ctypes` and `cryptography` (checked on
  the owner's device).
- Installed with one line (owner: "tek curl | sh linki"):
  `curl -fsSL https://raw.githubusercontent.com/barismd/BariStore/ashell/ashell/install.sh | sh`.
  Into Documents/BariStore (owner: `$HOME` cannot be written in a-Shell); no
  `cd` and no `exit` in the script (§ a-Shell).
- README is not touched on this branch (owner, 2026-11-29: "readme'ye hiç bir
  şey yazma"); it is main's.
- The pairing code is made when the device sends pair-setup M1 and shown in
  Picture in Picture (a-Shell cannot post notifications; owner: "canlı yayın").
  No sound, speech, terminal output or clipboard for the code by default
  (owner: Settings takes it on a number pad).
- The Pairing Lab (every way side by side, checks, reports) did its job and was
  removed (owner, 2026-11-30: "test kısımlarını sil"); it is in this branch's
  history, commit `fc1d13c` (`ashell/pairlab/`), should a way need checking
  again. The branch was `backup`, renamed `ashell` the same day.
- Commits are the owner's (barismd) with Claude as co-author. Code, comments,
  commits in English; the owner talks Turkish.
- The page and messages say "device", never "iPhone" (main's rule).
- Device tests come in batches the owner runs; keep their effort low.

## Pairing (device-proven, owner's iPhone 14, iOS 27.2.1, 2026-11-30)

`ashell/PAIRING.md` explains all of it with the code; read it before touching
`ashell/pairing/`. In short: a-Shell has no multicast entitlement, so a DNS-SD
announcement of `_remotepairing-pairable-host._tcp` is sent as a unicast
datagram to port 5353 of this device's own Wi-Fi IPv4 address, to the Wi-Fi
subnet's broadcast address and to en0's own IPv6 addresses (every one of the
twelve variants paired at full speed); mDNSResponder takes it only while its
own question is open, so it is sent every second while Settings' Developer Mode
page is shown; a new host identity per pairing, TTL 120 s, goodbyes at the
end and for leftovers at the next start; a silent looping sound and a Picture in
Picture canvas keep a-Shell running behind Settings and show the code
(Picture in Picture requested on the paused video before `play()`, never a
`play()` outside a tap: an iPhone opens the full-screen player otherwise).
Loopback (127.0.0.1, ::1, fe80::1%lo0) is listed but cannot be tapped;
LocalDevVPN, cellular, multicast, the limited broadcast, raw IP and
DNSServiceRegister do not work (PAIRING.md § 4). LocalDevVPN was on in every
successful try; pairing without it is untested.

## a-Shell (facts we rely on)

- Entitlements (a-Shell.entitlements, Info.plist): no
  `com.apple.developer.networking.multicast`, no NSBonjourServices; it has
  NSLocalNetworkUsageDescription, UIBackgroundModes audio, fetch,
  remote-notification, and sets AVAudioSession `.playback` at launch.
- `sh` without `-c` is dash (a piped script runs); `sh -c` is ios_system's toy
  `sh` (no `$(…)`).
- `$HOME` is the app container and read-only; Documents (the terminal's start),
  Library and tmp are writable.
- A script piped to `sh` runs in the terminal's own shell: a `cd` in it leaves
  the prompt there (owner, 2026-11-30: the prompt stayed in BariStore). Run
  `python3 "$DIR/pair.py"`; the program finds its files from `__file__`.
- a-Shell's web view drops requests it no longer needs (a poll cut short when
  a-Shell goes to the background); Python's `http.server` then prints a
  BrokenPipeError traceback in the terminal. Ignore BrokenPipeError and
  ConnectionResetError in the handler's writes and in the server's
  `handle_error` (`pair.py`).
- Commands that matter: `internalbrowser URL` (a-Shell's own WKWebView: media
  keep it running; `openurl` goes to Safari and leaves a-Shell with nothing
  playing), `ifconfig` (through `subprocess`), `pbcopy` (the web view's
  clipboard API does not work), `play` (AVPlayerViewController, a file only;
  a local HLS stream stayed black), `say`, `nc`, `ffmpeg`.
- Its WKWebView sets no `allowsInlineMediaPlayback`: on an iPhone a video's
  `play()` opens the full-screen player; on an iPad it plays inline.
- Sockets: UDP to own addresses and the subnet broadcast go; multicast and
  255.255.255.255 send fail with EHOSTUNREACH; multicast receive works (bind
  5353 with SO_REUSEPORT, join the group); raw IP EPERM; DNSServiceRegister
  through ctypes NoAuth. LocalDevVPN (a utun with 10.7.x; utun3 with 10.7.1.1
  there) reflects UDP and TCP sent to 10.7.0.1:P back to port P; the device's
  RemotePairing service answers at 10.7.0.1:49152 (not at its Wi-Fi address or
  127.0.0.1) with `allowsPairSetup: false`, so a host cannot dial and pair: the
  device must tap.

## Layout

`ashell/pairing/` the pairing (announcer, ways, mDNS, the pairable host, the
primitives) · `ashell/pair.py` + `ashell/page.html` the page that runs it ·
`ashell/install.sh` the install line's script · `ashell/tests/` the protocol
and a whole pairing against a mock device · `ashell/PAIRING.md` how it works.

## Rules

- `python3 -I ashell/tests/test_pairing.py` must pass on Linux. With
  `ORACLE=<binary>` it also checks SRP, SipHash and OPACK against main's Rust
  code (the oracle is a small Rust program over main's `src/srp.rs`,
  `src/siphash.rs`, `src/pairing/opack.rs`).
- No dead code, no extra files. Only what a-Shell needs lives on this branch.
- Never commit secrets, pairing records, keys, profiles or IPAs (`ashell/data/`
  is ignored).
- Bump `VERSION` in `ashell/pairing/__init__.py` on every functional change.
- Say "untested on device" until the owner confirms.
