# AGENTS.md: BariStore for a-Shell (branch `ashell`)

## Goal

BariStore (an app store for iPhone/iPad that signs and installs apps with a
free Apple ID, one device, no computer) for **a-Shell** (holzschu/a-shell, App
Store). rootshell, where BariStore 1.2.x runs, had its WebAssembly runtime
removed by its developer in a version not yet released (owner, 2026-11-29), so
the app may leave the App Store; a-Shell is the fallback platform.

This branch holds the whole a-Shell build, **1.2.4-alpha.6** (owner,
2026-12-01: "1.2.4 alpha 1 olarak ashell branchına tamamlanmış ve gerektiğinde
main'e taşınmaya hazır"; alpha.2 to alpha.6 have the fixes and wishes from
the owner's device tests): BariStore with nothing missing and nothing different
from main, in Python. It is ready to replace main's code when rootshell goes;
until then only this branch is touched. How it works:
`docs/how-it-works.md`; pairing: `docs/pairing.md`; Shortcuts:
`docs/shortcut.md`. main's design notes: `git show main:AGENTS.md` (behaviour
ported, not code to run).

## Decisions (owner)

- **Open Minis 1.1.2 is the base for the platform side** (owner, 2026-12-01:
  rootshell's port removed or over-changed things, "reconnecting", "restart
  itself"): the store runs until it is quit, makes its listener again when it
  stops answering, the page shows "Reconnecting…", and after an update it starts
  again into the new build at the same address. **Every fix and feature of main
  1.2.0–1.2.3 that is not rootshell's own is here** (list below).
- **Python** (a-Shell's Python 3.13). Read in holzschu/a-shell (BSD-3,
  2026-11-29): the only runtimes in a-Shell with BSD sockets are Python and
  Node (full a-Shell only, jitless V8); its WebAssembly (`wasm`, `wasm3`,
  `wasmkit`) has no sockets, so main's Rust/wasm program cannot run there; Lua,
  JavaScriptCore and Perl have no sockets or no crypto. Only the standard
  library, `cryptography` and Pillow (both shipped with a-Shell): nothing is
  installed with pip.
- **No audio** (owner, 2026-12-01: "audio kullanmayacağız"). Only what goes on
  behind another app needs a-Shell running in the background, and a Picture in
  Picture keeps it running and shows the task: pairing (the code; owner: "PiP
  aynı zamanda kod göndermeye de yarayacak"), and, by the same reasoning,
  Install to LiveContainer of an added IPA (LiveContainer downloads it from
  BariStore). Not JIT (owner, alpha.2: "JIT aktifleştirilsin yeter", as
  StikDebug): its app is served on a thread of its own and the task ends
  once it runs. Every other task needs a-Shell in front; a stop is noticed
  and said (`held.py`).
  WebKit pauses the video when a-Shell leaves the front (owner, alpha.1): the
  page plays it again (a muted video needs no tap); when iOS closes the
  Picture in Picture, the task sheet offers to show it again.
- Installed with one line (owner: "tek curl | sh linki"):
  `curl -fsSL https://raw.githubusercontent.com/barismd/BariStore/ashell/install.sh | sh`.
  The code in `~/Documents/.baristore/app` (`$HOME` cannot be written in
  a-Shell), the command in `~/Documents/bin/baristore`; no `cd`, no `exit`, no
  `python3 -c` in the script (§ a-Shell). The script does not start the store
  (it would read the pipe, not the terminal): it says to type `baristore`.
- README is a-Shell's on this branch since 1.2.4-alpha.2 (owner, 2026-12-01:
  "Readme'yi de yaz a-Shell'e göre"; before that it was main's, untouched).
- The pairing code is made when the device sends pair-setup M1 and shown in
  Picture in Picture (a-Shell cannot post notifications) and on the page.
- The Pairing Lab did its job and was removed (owner, 2026-11-30); it is in this
  branch's history (`fc1d13c`, `ashell/pairlab/`); the pairing tool that
  followed it (`ashell/pair.py`) up to `2dc00dd`. Its pairing record
  (`~/Documents/BariStore/data/pairing.plist`) is taken over at the first start.
- Commits are the owner's (barismd) with Claude as co-author. Code, comments,
  commits in English; the owner talks Turkish.
- The page and messages say "device", never "iPhone" (main's rule).
- Device tests come in batches the owner runs; keep their effort low.
- Messages short and plain (owner, 2026-12-01: "kısa ve öz olmalı. Lazımda
  logdan bakar zaten"): what happened and what to do, no explanation in
  parentheses; the log has the rest. A stop with no task cut short says
  nothing. Command answers (`refresh`, `openjit`) are one plain line: a
  Shortcut gets them as its result.
- An empty line in the store's window does nothing (`quit` quits): a
  Shortcut's Execute Command sent one, and the store quit as it started.
  The page's address (`running`) is kept across runs.
- JIT as StikDebug: universal.js / legacy.js behaviour, StikDebug's app lists,
  LiveContainer served with universal (its apps ask through its process;
  owner's report: Henge and AetherPS4 in LiveContainer had no JIT), a script
  per app in My Apps; `baristore openjit APP [script]` for Shortcuts, which
  starts the app at once (no page, no Picture in Picture).
- The tab bar's lens can be held and slid to another tab; sheets slide out
  as they slid in (owner, alpha.2). The lens only translates; its look grows
  on a layer inside it (a scale on it scaled its slide: it overran the bar's
  right end, alpha.3), measured once per slide and moved once a frame.
- Pairing and Install to LiveContainer, which wait for another app, have
  Cancel (owner, alpha.3: Pair again tapped by mistake could not be left).
- LiveContainer2 and LiveContainer3 are in the store (owner, alpha.4:
  LiveContainer offers its copies only when SideStore or AltStore installed
  it, and hands them to their URL schemes, which a-Shell cannot answer). They
  are LiveContainer.ipa made into the copy at signing time as LiveContainer's
  LCUtils.m archiveIPAWithBundleName does (`bundle.livecontainer_copy`:
  com.kdt.LiveContainerN, its own URL scheme, renamed executable with a new
  Mach-O UUID, the grey icon, PrimaryLiveContainerTeamId, no PlugIns, SideStore
  frameworks or intents), with the installed LiveContainer's app group;
  `Options.copy` keeps it for updates and refreshes.
- An enterprise certificate (.p12 + .mobileprovision) can sign instead of an
  Apple ID (owner, 2026-12-01), `enterprise.py`.
- The page looks like iOS 26 (Liquid Glass) but stays light: blur only on
  what floats (tab bar, sheets, toast); OLED black option. The logo is
  `logo.png` (rendered from `logo.svg`, which stays as its source).

## From main 1.2.x (ported) and what stayed rootshell's

Ported (not in Open Minis 1.1.2): the second factor's ways (each trusted number
texted or called, the devices, again; a 412 naming the number Apple has;
-22979/-22981 keep the last code; a refusal before any choice is NoCode so the
other client is tried; an Apple ID with nowhere to send a code is NoCode at
once); `au=repair` is signed in (an Apple ID without a second factor; it wins
over hsc 409); the current-Mac client claim and the advertised one, Android
anisette servers refused, anisette servers chosen and added in Options; the
Shortcuts (`baristore`, `baristore refresh`, here a-Shell's Execute Command);
`baristore refresh` in the terminal or in the running store; why iOS stopped
the store, said once on the page, in the log and in a task that failed
meanwhile; Local Network asked before the first pairing; Wi-Fi checked at
every connection (1.2.0 kept the start's answer); no knocking on every port on
mobile data or with LocalDevVPN off (1.2.0/1.2.1); certificate export/import
(.p12) and the certificate list; LiveContainer's certificate, its sources and
Install to LiveContainer (from a source, and of an added IPA); custom App IDs
and reusing one; app icons the user picks; Increased Memory Limit; beta tracks
and updates; one task at a time (here a busy store says so).

Left out as rootshell's own: its WebAssembly runtime and everything built for
it (the async runtime, knocking on its own port before accept, 64 KB answer
slots), Location Diary Mode, quitting after 3 idle minutes and the ⏻ button,
OSC links and notifications, `.rootshellrc`, `ifconfig.txt`, rootshell's
Bonjour lookup for the RemotePairing port (here: the port found last time, then
the Open Minis search, on Wi-Fi only), releases with a SHA-256 for updates
(here: the branch's tarball, its version and every file checked), "open the
store again after an update" (here it starts again by itself, as on Minis).

## Pairing (device-proven, owner's iPhone 14, iOS 27.2.1, 2026-11-30)

`docs/pairing.md` explains all of it with the code; read it before touching
`baristore/pairing/`. In short: a-Shell has no multicast entitlement, so a
DNS-SD announcement of `_remotepairing-pairable-host._tcp` is sent as a unicast
datagram to port 5353 of this device's own Wi-Fi IPv4 address, to the Wi-Fi
subnet's broadcast address and to en0's own IPv6 addresses (every one of the
twelve variants paired at full speed); mDNSResponder takes it only while its
own question is open, so it is sent every second while Settings' Developer Mode
page is shown; a new host identity per pairing, TTL 120 s, goodbyes at the
end and for leftovers at the next start. In the proven tries a silent looping
sound and a Picture in Picture kept a-Shell running behind Settings; this build
uses the Picture in Picture alone (requested on the paused video before
`play()`, never a `play()` outside a tap: an iPhone opens the full-screen
player otherwise). Loopback (127.0.0.1, ::1, fe80::1%lo0) is listed but cannot
be tapped; LocalDevVPN, cellular, multicast, the limited broadcast, raw IP and
DNSServiceRegister do not work (pairing.md § 4). LocalDevVPN was on in every
successful try; pairing without it is untested.

## a-Shell (facts we rely on)

- Entitlements (a-Shell.entitlements, Info.plist): no
  `com.apple.developer.networking.multicast`, no NSBonjourServices; it has
  NSLocalNetworkUsageDescription, UIBackgroundModes audio, fetch,
  remote-notification, and sets AVAudioSession `.playback` at launch. No
  notification API for scripts.
- `sh` without `-c` is dash (a piped script runs); `sh -c` is ios_system's toy
  `sh` (no `$(…)`). ios_system joins a command's arguments and splits them
  again (`ios_execv`): no multi-line `python3 -c`. `tar` is bsdtar.
- `$HOME` is the app container and read-only; Documents (the terminal's start),
  Library and tmp are writable. `~/Documents/bin` is on PATH, and a file there
  starting with `#!/usr/bin/env python3` runs through Python (ios_system reads
  the first line).
- A script piped to `sh` runs in the terminal's own shell: a `cd` in it leaves
  the prompt there (owner, 2026-11-30).
- a-Shell's web view drops requests it no longer needs (a poll cut short when
  a-Shell goes to the background); Python's `http.server` then prints a
  BrokenPipeError traceback in the terminal. Ignore BrokenPipeError and
  ConnectionResetError in the handler's writes and in the server's
  `handle_error` (`web.py`).
- `internalbrowser URL` loads the window's own WKWebView ("a-Shell navigator":
  back, a terminal button that goes back to the terminal and loads its own page
  in that web view, reload, forward). That web view allows every navigation, so
  an app link on the page goes nowhere: other apps are opened with `openurl`
  (`windowScene.open`), run through `subprocess`; `isForeground` says whether
  a-Shell is in front. Its WKWebView sets no `allowsInlineMediaPlayback`: on an
  iPhone a video's `play()` opens the full-screen player; on an iPad it plays
  inline.
- Commands BariStore runs: `ifconfig`, `internalbrowser`, `openurl`,
  `isForeground`, `pbcopy` (all through `subprocess.run(..., capture_output=True)`);
  `TERM_PROGRAM=a-Shell` says BariStore runs in a-Shell. `isForeground` run
  from one of Python's threads finds no window session and answers 0 (in
  front) every time, and iOS leaves a-Shell running for some seconds behind
  another app: so after `openurl` the page's beacon on going hidden is what
  says the app opened (alpha.1 and alpha.3 said LiveContainer did not open
  when it had).
- Shortcuts' Execute Command with "Open the app: No" runs the command in
  a-Shell's extension, stdout and stderr together as the Shortcut's result
  (Refresh all ran so on the owner's device); a command started from a
  Shortcut begins in the App Group folder (BariStore moves to Documents).
- `shutil.rmtree` is not used, nor `tempfile.TemporaryDirectory` (its
  clean-up is rmtree): in the running store (other threads) it hung the
  whole process on the device, in Clear cache (alpha.1) and in the page's
  update, which compiled into one (alpha.4/5; `baristore update`, alone,
  went through). `state.remove_tree` deletes name by name; the update
  compiles the new build in memory.
- `/var` is a link to `/private/var`: the command's path and `$HOME` name the
  same folder each their way, so paths are compared resolved (alpha.1 and
  alpha.2 could not update themselves from the page: "BariStore runs from
  /var/mobile/…, not from its install"; the install line updates them).
- Shortcuts' Execute Command runs a command that is not one of a-Shell's
  "local" ones in the app (it comes to the front); when a command already runs
  in the window, a-Shell opens another window for it.
- Python 3.13 with every socket option, threads, `http.server`, `ssl`,
  `ctypes`; `cryptography` 3.4.8 built without Rust (only its OpenSSL
  bindings: no API newer than 3.4) and Pillow. Two Python interpreters can run
  at once; a command's modules may stay loaded between runs (the launcher lets
  them go before it imports).
- Sockets: UDP to own addresses and the subnet broadcast go; multicast and
  255.255.255.255 send fail with EHOSTUNREACH; multicast receive works (bind
  5353 with SO_REUSEPORT, join the group); raw IP EPERM; DNSServiceRegister
  through ctypes NoAuth. LocalDevVPN (a utun with 10.7.x; utun3 with 10.7.1.1
  there) reflects UDP and TCP sent to 10.7.0.1:P back to port P; the device's
  RemotePairing service answers at 10.7.0.1:49152 (not at its Wi-Fi address or
  127.0.0.1) with `allowsPairSetup: false`, so a host cannot dial and pair: the
  device must tap.

## Layout

`baristore/` the package (version in `__init__.py`): `command.py` (the
`baristore` command, copied to `~/Documents/bin`), `launcher.py` (runs it again
into a new build), `main.py` (the commands, the window), `app.py` (the store's
state and tasks), `web.py` (the page's server, shares), `page.html` (the page,
its Picture in Picture), `ashell.py` (a-Shell's commands), `held.py` (iOS
stopping a-Shell), `update.py`, `store.py`, `install.py`, `icons.py`,
`doctor.py`, `state.py`, `log.py`, `http.py`, `der.py`, `crypto.py`, `srp.py`;
`apple/` (anisette, GrandSlam, developer portal); `sign/` (code signature,
bundles, zip, PKCS#12); `device/` (RemotePairing, TLS-PSK, TCP, RemoteXPC,
session, services, JIT); `pairing/` (the pairable host, its ways, the Pair
flow); `certs/`, `logo.svg`. `install.sh` (at the root) the install line's
script. `tests/` (Linux), `tests/peers/` (the Rust peers). `docs/`.

## Rules

- Every test passes on Linux, with a-Shell's `cryptography` 3.4.8 too:
  `for t in tests/test_*.py; do python3 -I "$t"; done`. With `ORACLE=<binary>`
  SRP, SipHash and OPACK are checked against main's Rust code: copy them, then
  build `tests/peers/oracle`:
  `mkdir -p tests/peers/oracle/main-src && for f in srp.rs siphash.rs pairing/opack.rs; do git show main:src/$f > tests/peers/oracle/main-src/$(basename $f); done && (cd tests/peers/oracle && cargo build --release)`.
  `SMOLPEER=<binary>` (`tests/peers/smolpeer`, `cargo build --release`) runs
  the TCP stack against smoltcp; `BARISTORE_RUST=<main's baristore, native>`
  compares signatures page for page. Check the page (every sheet, the Picture
  in Picture faces, Reconnecting…) in Chromium after changing it.
- No dead code, no extra files. Only what a-Shell needs lives on this branch.
- Never commit secrets, pairing records, keys, profiles or IPAs.
- Bump `VERSION` in `baristore/__init__.py` on every functional change: the
  installed stores update to what this branch's `__init__.py` says.
- Say "untested on device" until the owner confirms.

## On device

Most of 1.2.4-alpha.2 seen working by the owner ("çoğu şey ok"). Seen working
(1.2.4-alpha.1, their device, iPhone14,5): the
install line, the store in a-Shell's browser, pairing with the Picture in
Picture (play tapped by hand after leaving a-Shell), sign-in, install and
signing (about a second), Refresh all from a Shortcut in the background,
Clear stored IPAs, the running store found again by the Shortcut, LiveContainer
receiving the certificate.

Reported in alpha.2 and changed in alpha.3: the Show Picture in Picture
button stayed while it was shown and went when it closed (now its own
record of being shown, asked every second); back in a-Shell iOS closes the
Picture in Picture; JIT held the Picture in Picture (now served on a thread);
the page could not update itself (paths compared resolved).

Reported in alpha.3 and changed in alpha.4: Pair again could not be
cancelled; the pairing sheet's button came and went as it slid in;
"LiveContainer did not open" after it had; the lens overran the bar's right
end and stuttered while slid.

Untested on device (1.2.4-alpha.6): the page's update (alpha.4 and alpha.5
stopped the store at it); LiveContainer2 and LiveContainer3 (that
LiveContainer sees and uses them); Cancel; the page's beacon deciding that
LiveContainer opened; the lens slid; the Picture in Picture playing on by
itself behind Settings and its Show again button; the lens slid between tabs;
sheets sliding out; the update from the page and the restart into it; JIT
served on a thread with no Picture in Picture (LiveContainer with universal;
Henge, AetherPS4); `baristore openjit`; the enterprise certificate; the
listener made again after a suspension; saving an export when the browser
gives no share sheet.
