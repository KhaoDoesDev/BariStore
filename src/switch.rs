//! Options › Switch to a-Shell (owner, 2026-12-01). rootshell 1.0.18 took
//! out the WebAssembly runtime, and BariStore goes on in a-Shell (1.3.0 on
//! main). This makes one file of everything BariStore keeps here, sealed
//! with a password the user chooses; BariStore for a-Shell opens it on its
//! first page ("Switching from another version?") and goes on from it: no
//! setup, no pairing, no sign-in. a-Shell's build keeps the same files under
//! the same names and in the same formats (its `baristore/switch.py` reads
//! this file). IPAs and the picture cache stay behind; the user's app icons
//! and the icons of apps added from a file (their IPA stays behind) come.
//!
//! The file, UTF-8 JSON: `{"baristore_switch": 1, "kdf": "pbkdf2-sha256",
//! "iterations": N, "salt": b64(16), "nonce": b64(12), "data": b64(sealed)}`,
//! `sealed` AES-256-GCM of the payload with `AAD`, its tag last, under the
//! 32-byte PBKDF2-HMAC-SHA256 of the password's UTF-8 (the page sends it in
//! NFC). The payload, UTF-8 JSON: `{"from": "rootshell", "version",
//! "made" (unix seconds), "files": {name: b64}}`.

use aes_gcm::aead::{Aead, KeyInit, Payload};
use aes_gcm::{Aes256Gcm, Nonce};
use base64::Engine;
use hmac::{Hmac, Mac};
use sha2::Sha256;
use std::collections::BTreeMap;

use crate::{icons, install, logf, state};

pub const NAME: &str = "BariStore-Switch.json";
const AAD: &[u8] = b"BariStore switch 1";
const ITERATIONS: u32 = 600_000;
/// The shortest password the file is sealed with: the file may leave this
/// device, and a short one can be guessed.
const SHORTEST: usize = 10;

/// What goes, under the names BariStore keeps them by here and in a-Shell:
/// the Apple ID session (no password: BariStore never has it), the
/// signing key, the team, the pairing and its host UUID, the apps, sources
/// and settings. The anisette identities (`anisette-*.plist`) go too: Apple
/// then sees the same machine and asks for no new code.
const FILES: [&str; 11] = ["account.plist", "anisette-server", "team", "signing-key.der", "pairing.plist",
                           "host-uuid", "device-port", "installed.json", "sources.json", "defaults-seen",
                           "settings.json"];

/// Why `password` will not do, if it will not.
fn weak(password: &str) -> Option<String> {
    let mut chars = password.chars();
    let first = chars.next();
    if password.chars().count() < SHORTEST {
        Some(format!("Use at least {SHORTEST} characters."))
    } else if password.trim() != password {
        Some("No spaces at the start or the end.".into())
    } else if chars.all(|c| Some(c) == first) {
        Some("Use more than one character.".into())
    } else {
        None
    }
}

/// The switch file, sealed with `password`.
pub fn make(password: &str) -> Result<Vec<u8>, String> {
    if let Some(why) = weak(password) {
        return Err(why);
    }
    let files = collect();
    if !files.contains_key("pairing.plist") && !files.contains_key("account.plist") {
        return Err("Nothing to take along yet: set BariStore up in a-Shell instead.".into());
    }
    let b64 = base64::engine::general_purpose::STANDARD;
    let listed: serde_json::Map<String, serde_json::Value> =
        files.iter().map(|(k, v)| (k.clone(), b64.encode(v).into())).collect();
    let made = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_secs();
    let payload = serde_json::json!({"from": "rootshell", "version": env!("CARGO_PKG_VERSION"), "made": made,
                                     "files": listed});
    let file = seal(payload.to_string().as_bytes(), password, &rand::random(), &rand::random(), ITERATIONS);
    logf!("switch: the file holds {} files ({} KB)", files.len(), file.len() / 1000);
    Ok(file)
}

/// The files that go, by the names a-Shell's build keeps them under.
fn collect() -> BTreeMap<String, Vec<u8>> {
    let mut paths: Vec<(String, std::path::PathBuf)> = FILES.iter().map(|n| (n.to_string(), state::path(n))).collect();
    for entry in std::fs::read_dir(state::home()).into_iter().flatten().flatten() {
        let name = entry.file_name().to_string_lossy().into_owned();
        if name.starts_with("anisette-") && name.ends_with(".plist") {
            paths.push((name, entry.path()));
        }
    }
    for e in install::installed() {
        for icon in [&e.custom_icon, &e.options.icon] {
            if icons::custom_icon(icon).is_some() {
                paths.push((format!("app-icons/{icon}"), icons::custom_dir().join(icon)));
            }
        }
        if e.icon_url.starts_with("ipa:") {
            let path = icons::path(&e.icon_url, icons::ICON);
            paths.push((format!("icons/{}", path.file_name().unwrap_or_default().to_string_lossy()), path));
        }
    }
    paths.into_iter().filter_map(|(name, path)| std::fs::read(path).ok().map(|b| (name, b))).collect()
}

fn seal(plain: &[u8], password: &str, salt: &[u8; 16], nonce: &[u8; 12], iterations: u32) -> Vec<u8> {
    let key = derive(password, salt, iterations);
    let sealed = Aes256Gcm::new_from_slice(&key).expect("a 32-byte key")
        .encrypt(Nonce::from_slice(nonce), Payload { msg: plain, aad: AAD })
        .expect("sealing in memory");
    let b64 = base64::engine::general_purpose::STANDARD;
    serde_json::json!({"baristore_switch": 1, "kdf": "pbkdf2-sha256", "iterations": iterations,
                       "salt": b64.encode(salt), "nonce": b64.encode(nonce), "data": b64.encode(sealed)})
        .to_string().into_bytes()
}

/// PBKDF2-HMAC-SHA256 of one 32-byte block, checking in as it goes: about
/// a second of work in rootshell's worker, while the page keeps answering.
fn derive(password: &str, salt: &[u8], iterations: u32) -> [u8; 32] {
    let mac = <Hmac<Sha256> as Mac>::new_from_slice(password.as_bytes()).expect("HMAC takes any key");
    let mut first = mac.clone();
    first.update(salt);
    first.update(&1u32.to_be_bytes());
    let mut u: [u8; 32] = first.finalize().into_bytes().into();
    let mut out = u;
    for i in 1..iterations {
        let mut m = mac.clone();
        m.update(&u);
        u = m.finalize().into_bytes().into();
        out.iter_mut().zip(u).for_each(|(o, b)| *o ^= b);
        if i % 4096 == 0 {
            crate::rt::check_in();
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn derives_as_pbkdf2() {
        let mut want = [0u8; 32];
        pbkdf2::pbkdf2_hmac::<Sha256>(b"correct horse battery", b"0123456789abcdef", 5000, &mut want);
        assert_eq!(derive("correct horse battery", b"0123456789abcdef", 5000), want);
        // RFC 7914 § 11: PBKDF2-HMAC-SHA256("passwd", "salt", 1), its first 32 bytes.
        assert_eq!(hex::encode(derive("passwd", b"salt", 1)),
                   "55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc");
    }

    #[test]
    fn opens_with_its_password() {
        let file = seal(b"{\"files\":{}}", "a good password", &[7; 16], &[9; 12], 1000);
        let env: serde_json::Value = serde_json::from_slice(&file).unwrap();
        assert_eq!(env["baristore_switch"], 1);
        assert_eq!(env["iterations"], 1000);
        let b64 = base64::engine::general_purpose::STANDARD;
        let sealed = b64.decode(env["data"].as_str().unwrap()).unwrap();
        let open = |pw: &str| Aes256Gcm::new_from_slice(&derive(pw, &[7; 16], 1000)).unwrap()
            .decrypt(Nonce::from_slice(&[9; 12]), Payload { msg: &sealed, aad: AAD });
        assert_eq!(open("a good password").unwrap(), b"{\"files\":{}}");
        assert!(open("a good passwore").is_err());
    }

    #[test]
    fn short_passwords_are_refused() {
        assert!(weak("short").is_some());
        assert!(weak("aaaaaaaaaaaa").is_some());
        assert!(weak(" leading space here").is_some());
        assert!(weak("çok güzel şifre").is_none());
    }
}
