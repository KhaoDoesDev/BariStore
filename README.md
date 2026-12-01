<p align="center"><img src="assets/baristore.svg" width="112" alt="BariStore"></p>

<h1 align="center">BariStore</h1>

<p align="center"><b>An app store for iPhone and iPad that needs no computer.</b><br>
Install, refresh and update sideloaded apps with a free Apple ID, on the device you hold.</p>

<p align="center"><b>This is BariStore for Open Minis, kept at 1.1.3.</b><br>
<a href="https://github.com/barismd/BariStore#readme">BariStore for a-Shell</a> ·
<a href="https://github.com/barismd/BariStore/blob/main/docs/switching.md">Switching to a-Shell</a> ·
<a href="https://github.com/barismd/BariStore/releases/tag/v1.1.3">Release 1.1.3</a></p>

> [!IMPORTANT]
> Apple removed Open Minis from the App Store, so **BariStore goes on in
> [a-Shell](https://apps.apple.com/app/id1473805438) or [a-Shell mini](https://apps.apple.com/app/id1543537943)**:
> updates, fixes, new features and support come only there. **Already using it in Open Minis?** It keeps working,
> and it updates itself to 1.1.3 (Options › Update BariStore, or `baristore update`). **It can no longer be
> installed in Open Minis.**
>
> **Switching takes a minute:** 1.1.3's **Options › Switch to a-Shell** makes one file of everything, locked with
> a password you choose, and BariStore in a-Shell (or a-Shell mini) takes it on its first page (**Switching from
> another version?**): no setup, no pairing, no sign-in. [How](https://github.com/barismd/BariStore/blob/main/docs/switching.md).

<p align="center">
<img src="docs/screens/featured.jpg" width="200" alt="Featured">&nbsp;
<img src="docs/screens/app.jpg" width="200" alt="An app">&nbsp;
<img src="docs/screens/my-apps.jpg" width="200" alt="My Apps">
</p>

## Why BariStore

- **No computer, no second device.** Pairing, signing and installing all happen on the iPhone or iPad itself.
- **Developer Mode does not need to have been on.** Pairing makes it appear in Settings; BariStore shows where to tap.
- **Uses none of your 3 app slots.** It runs inside [Open Minis](https://apps.apple.com/app/id6759188481) and works like an App Store app.
- **Refresh in seconds.** A refresh renews the apps' profiles: nothing is downloaded, signed or uploaded again (apps signed with an older certificate are signed again).
- **JIT with one tap** for emulators and other JIT apps, right from BariStore.
- **Sources and updates.** App sources, any IPA from Files (a newer build of one updates it in place), one-tap updates, and per-app beta tracks (Off, nightly, alpha…).
- **Fast on the device.** Hashing runs on the processor's SHA instructions and signing uses every core.
- **Your App IDs under control.** See what uses each one, reuse the App IDs of deleted apps or type your own, keep or drop extensions, ask for Increased Memory Limit (later too: an update keeps it).
- **Your own app icons.** Pick any picture as an app's icon when you install it, or change it later.
- **Install into LiveContainer.** Send an app from Featured or an IPA from Files straight into LiveContainer; an app from one of your sources arrives with its source.
- **One Apple ID on your iPhone and your iPad.** Export the signing certificate on one and import it on the other: both sign with it, and neither stops the other's apps. BariStore never revokes a certificate without asking.
- **Works with the other tools.** SideStore, AltStore, LiveContainer + SideStore and StikDebug get the pairing file; the stores and LiveContainer get the signing certificate, so they can refresh themselves too.

## Install

BariStore can no longer be installed in Open Minis: install it in
[a-Shell or a-Shell mini](https://github.com/barismd/BariStore#install). Where it is installed, type `baristore`;
1.1.3 is the last Open Minis build, and its update check finds itself up to date after it.

## Safe by design

- **Your password never leaves your device** and is never saved: Apple's sign-in turns it into a one-time proof on the device.
- **There is no BariStore server.** No accounts, no analytics. BariStore talks only to Apple, an anisette server and the sources you add.
- **The anisette server never sees your Apple ID.** It only supplies device-identity data from a random identifier. Options › Anisette server lets you pick one or add your own.
- **Open source.** BariStore (MIT), Open Minis and the stores it offers (SideStore, LiveContainer, AltStore) are all open source.
- **Your keys stay with you.** The pairing record, session and signing key are stored privately inside Open Minis.

## Free Apple ID limits (Apple's)

Apps last **7 days** (Refresh all renews them), **3** apps at a time (BariStore does not count; LiveContainer runs
many apps inside one), **10** App IDs per 7 days (each app extension needs one; "Remove extensions" saves them).
A paid developer account has none of these limits: BariStore notices it.

## Build

One static Rust binary for Open Minis (aarch64 musl): `./scripts/build.sh` (needs `pip install ziglang`), tests with
`cargo test`. How it works and what has been verified on a device: [AGENTS.md](AGENTS.md).

## Licence

MIT, see [LICENSE](LICENSE). Third-party notices: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Not affiliated with Apple.
