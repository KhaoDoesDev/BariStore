<p align="center"><img src="baristore/logo.png" width="112" alt="BariStore"></p>

<h1 align="center">BariStore</h1>

<p align="center"><b>An app store for iPhone and iPad that needs no computer.</b><br>
Install, refresh and update sideloaded apps with a free Apple ID.</p>

<p align="center"><a href="https://barismd.github.io/BariStore/">Website</a> ·
<a href="#install">Install</a> ·
<a href="docs/shortcut.md">Shortcuts</a> ·
<a href="docs/how-it-works.md">How it works</a></p>

> [!NOTE]
> BariStore runs in [a-Shell](https://apps.apple.com/app/id1473805438) or
> [a-Shell mini](https://apps.apple.com/app/id1543537943). Using it in Open Minis or rootshell? It keeps working,
> and Options › Switch to a-Shell brings everything here in one file:
> [About users on Minis & rootshell](docs/switching.md).

<p align="center">
<img src="docs/screens/featured.jpg" width="200" alt="Featured">&nbsp;
<img src="docs/screens/app.jpg" width="200" alt="An app">&nbsp;
<img src="docs/screens/my-apps.jpg" width="200" alt="My Apps">
</p>

## Install

**Before you install**, once (iOS 27 or newer):

1. Install [a-Shell](https://apps.apple.com/app/id1473805438) or
   [a-Shell mini](https://apps.apple.com/app/id1543537943), and
   [LocalDevVPN](https://apps.apple.com/app/id6755608044), from the App Store.
2. **Developer Mode: On** (Settings › Privacy & Security › Developer Mode, then Restart). Not listed? It appears
   once BariStore starts pairing.
3. **LocalDevVPN:** on Wi-Fi, open it and tap **Connect**.
4. **Local Network:** tap **Allow** when a-Shell asks (BariStore asks before pairing; turned down: Settings ›
   Privacy & Security › Local Network › a-Shell).

**Install:** paste this line into a-Shell and press Return:

```sh
curl -fsSL https://barismd.github.io/BariStore/install.sh | sh
```

Then type `baristore`. The store opens in a-Shell; pairing and sign-in follow there. While you pair, a Picture in
Picture keeps BariStore running behind Settings and shows the code.

## Use

> [!TIP]
> **Shortcuts make it one tap:** BariStore on the Home Screen, Refresh all (in the background, every day if you
> like) and Open an app with JIT. [How to make them](docs/shortcut.md).

| Command | |
|---|---|
| `baristore` | Opens the store. |
| `baristore refresh` | Refreshes all apps, without opening the store. |
| `baristore openjit APP` | Opens an app with JIT (`APP`: its identifier, as My Apps shows it). |
| `baristore update` | Updates BariStore. |
| `baristore log` | Prints the log, to share when something goes wrong. |

BariStore runs in its a-Shell window until you quit it (Options › Quit BariStore, or type `quit` there). Keep
a-Shell open while it works: iOS stops a-Shell in the background. Pairing and Install to LiveContainer keep it
running behind other apps with their Picture in Picture.

## What it does

- **No computer, no second device:** pairing, signing and installing happen on the iPhone or iPad itself.
- **None of your 3 app slots:** it runs inside a-Shell or a-Shell mini, App Store apps.
- **Refresh in seconds:** only the profiles are renewed, nothing is signed or uploaded again.
- **JIT with one tap** for emulators and other JIT apps, inside LiveContainer too.
- **Sources and updates:** app sources, any IPA from Files, one-tap updates, beta tracks per app.
- **Your App IDs, your icons:** reuse or type App IDs, keep or drop extensions, Increased Memory Limit, any
  picture as an app's icon.
- **LiveContainer:** send an app or an IPA straight into it; LiveContainer2 and LiveContainer3 run more apps at
  once.
- **iPhone and iPad with one Apple ID:** export the certificate on one, import it on the other.
- **Enterprise certificate support.**
- **Works with the other tools:** SideStore, AltStore, LiveContainer and StikDebug get the pairing file or the
  certificate.

More: [BariStore Shortcuts](docs/shortcut.md) · [How it works](docs/how-it-works.md) ·
[Pairing in a-Shell](docs/pairing.md) · [About users on Minis & rootshell](docs/switching.md)

MIT licence ([LICENSE](LICENSE)). Not affiliated with Apple.
