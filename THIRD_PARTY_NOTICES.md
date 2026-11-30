# Third-party notices

The code on this branch (`ashell/`) is MIT and written for this project. No
third-party source code is copied into it.

## Runtime

It runs on a-Shell's own Python 3.13 and uses only its standard library and,
when present, `cryptography` (Apache-2.0 OR BSD-3-Clause; ChaCha20-Poly1305 and
Ed25519). Without it, `pairing/crypto.py` uses its own pure-Python
implementations written from RFC 8439 and RFC 8032.

## Read for behaviour and protocols

* holzschu/a-shell and ios_system (BSD-3-Clause): a-Shell's entitlements,
  Info.plist, commands and its `sh`.
* idevice (MIT): the pairable host (TXT keys, handshake, pair-setup, the
  pairing file), RPPairing framing.
* siboot (MIT) and BariStore's own Rust code on `main` (`src/pairing`,
  `src/srp.rs`, `src/mdns.rs`): the same host, device-proven; the Python code
  was checked byte for byte against the Rust code.
* seomin0610/LocalDevVPN: how it swaps addresses for 10.7.0.1.
* RFC 6762/6763 (mDNS, DNS-SD), RFC 5054 (SRP), RFC 5869 (HKDF), RFC 8439,
  RFC 8032, Apple's OPACK as documented by the projects above.

The rest of BariStore and its notices are on `main`.
