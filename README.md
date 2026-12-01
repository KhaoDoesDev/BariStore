<p align="center"><img src="assets/baristore.svg" width="112" alt="BariStore"></p>

<h1 align="center">BariStore</h1>

<p align="center"><b>An app store for iPhone and iPad that needs no computer.</b><br>
Install, refresh and update sideloaded apps with a free Apple ID.</p>

<p align="center"><a href="https://github.com/barismd/BariStore#readme">BariStore for a-Shell</a> ·
<a href="https://github.com/barismd/BariStore/blob/main/docs/switching.md">Switching to a-Shell</a> ·
<a href="https://github.com/barismd/BariStore/releases/tag/v1.2.4">Release 1.2.4</a></p>

> [!IMPORTANT]
> **BariStore for rootshell, kept at 1.2.4.** rootshell 1.0.18 took out the WebAssembly runtime BariStore runs in,
> so BariStore goes on in [a-Shell](https://apps.apple.com/app/id1473805438) or
> [a-Shell mini](https://apps.apple.com/app/id1543537943): updates, fixes, new features and support come only
> there. **Already using it in rootshell?** It keeps working, and it updates itself to 1.2.4
> (Options › Update BariStore, or `baristore update`). **It can no longer be installed in rootshell.**
>
> **Switching takes a minute:** 1.2.4's **Options › Switch to a-Shell** makes one file of everything, locked with
> a password you choose, and BariStore in a-Shell (or a-Shell mini) takes it on its first page (**Switching from another
> version?**): no setup, no pairing, no sign-in. [How](https://github.com/barismd/BariStore/blob/main/docs/switching.md).

<p align="center">
<img src="docs/screens/featured.jpg" width="200" alt="Featured">&nbsp;
<img src="docs/screens/app.jpg" width="200" alt="An app">&nbsp;
<img src="docs/screens/my-apps.jpg" width="200" alt="My Apps">
</p>

## Use

> [!TIP]
> **Two Shortcuts make it one tap** ([how to make them](docs/shortcut.md), a minute each):
>
> - **BariStore** on the Home Screen: **Open Local Shell** (rootshell), Command `baristore`. Opens the store in
>   Safari. Optionally **Connect LocalDevVPN** first, so LocalDevVPN needs no tap.
> - **Refresh all**: **Connect LocalDevVPN**, **Wait** 1 second, **Open Local Shell**, Command
>   `baristore refresh`. Renews every app without opening the store.

| Command | |
|---|---|
| `baristore` | Opens the store in Safari. |
| `baristore refresh` | Refreshes all apps, without opening the store. |
| `baristore update` | Updates BariStore. |
| `baristore log` | Prints the log, to share when something goes wrong. |

BariStore runs in its rootshell tab and quits after 3 minutes without use, or with **⏻** on its page.

## What it does

- **No computer, no second device:** pairing, signing and installing happen on the iPhone or iPad itself.
- **None of your 3 app slots:** it runs inside rootshell, an App Store app.
- **Refresh in seconds:** only the profiles are renewed, nothing is signed or uploaded again.
- **JIT with one tap** for emulators and other JIT apps.
- **Sources and updates:** app sources, any IPA from Files, one-tap updates, beta tracks per app.
- **Your App IDs, your icons:** reuse or type App IDs, keep or drop extensions, Increased Memory Limit, any
  picture as an app's icon.
- **LiveContainer:** send an app or an IPA straight into it.
- **iPhone and iPad with one Apple ID:** export the certificate on one, import it on the other.
- **Works with the other tools:** SideStore, AltStore, LiveContainer and StikDebug get the pairing file or the
  certificate.

More: [BariStore Shortcuts](docs/shortcut.md) · [How it works](docs/how-it-works.md)

MIT licence ([LICENSE](LICENSE)). Not affiliated with Apple.
