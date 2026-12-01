# About users on Minis & rootshell

BariStore first ran in **Open Minis**, then in **rootshell**. Apple removed Open Minis from the App Store, and
rootshell 1.0.18 took out the WebAssembly runtime BariStore ran in. BariStore now runs in
[a-Shell](https://apps.apple.com/app/id1473805438) or [a-Shell mini](https://apps.apple.com/app/id1543537943) (version 1.3.0 and newer; it works the same in both, mini is
smaller): this is where its updates, fixes, new features and support go on. Below, read a-Shell mini where it
says a-Shell if that is the one you take.

## Still using BariStore in Open Minis or rootshell?

- **It keeps working.** Your apps keep refreshing as before.
- **It still updates itself**, once more: to **1.1.3** in Open Minis and to **1.2.4** in rootshell (Options ›
  Update BariStore, or `baristore update`). Those last builds change nothing else: they say that BariStore goes on
  in a-Shell, and they can move everything there.
- **It can no longer be installed there.** The install line now installs BariStore in a-Shell and a-Shell mini
  only.
- Their code stays on GitHub: [Open Minis](https://github.com/barismd/BariStore/tree/minis#readme) (1.1.x) and
  [rootshell](https://github.com/barismd/BariStore/tree/rootshell#readme) (1.2.x).

## Switching to a-Shell

One file takes everything along: your Apple ID session, the signing certificate, the pairing with your device,
your apps with their App IDs, your sources and settings. In a-Shell there is no setup, no pairing and no sign-in
to do again, and your apps keep running.

1. In BariStore on Open Minis or rootshell, update to the last build (1.1.3 or 1.2.4). It shows **BariStore works
   better in a-Shell** at the start; tap **Switch easily** (or **Options › Switch to a-Shell**, always at the top).
2. Choose a new password (at least 10 characters) and tap **Make the file**.
3. Tap **Save the file**, then **Save to Files** › **On My iPhone** (or iPad) › **a-Shell** (or **a-Shell
   mini**). No share sheet? Tap
   **Copy it instead**.
4. Install [a-Shell](https://apps.apple.com/app/id1473805438) or [a-Shell mini](https://apps.apple.com/app/id1543537943) from the App Store, open it and run:

   ```sh
   curl -fsSL https://barismd.github.io/BariStore/install.sh | sh
   ```

5. Type `baristore`. At the bottom of the setup page tap **Switching from another version?** The file saved in
   a-Shell's folder is already chosen (or **Choose the file**, or **Paste it**). Type the password and tap
   **Switch**.
6. Done: the store opens with your apps. A file BariStore found in a-Shell's folder is deleted by itself; delete
   one you saved elsewhere. From then on use BariStore in a-Shell; the old one can be deleted.

LocalDevVPN and Developer Mode stay as they were. Make the file when you are ready to switch: apps installed in
the old BariStore after it are not in it.

## What the file holds, and how it is kept safe

It holds what BariStore keeps: the Apple ID session (never your password: BariStore never kept it), the anisette
identity Apple knows the session by, the development certificate's private key, the pairing record and the host
UUID your device knows BariStore by, the list of installed apps with their App IDs and options, your own app icons,
your sources and settings. IPAs stay behind: an app from a source downloads its IPA again when it must be signed
again; an app you added as an IPA asks for it only then.

- It is encrypted with **AES-256-GCM**, its key made from your password with **600 000 rounds of
  PBKDF2-HMAC-SHA256** and a random salt. Without the password nobody can open it; with it, someone could use your
  Apple ID's developer session and sign apps as you. A wrong password, or a file changed in any way, is refused,
  and nothing changes.
- Choose a new password you use nowhere else. Never keep or send the file and its password together, and do not
  upload the file anywhere.
- Delete the file once BariStore works in a-Shell. Forgot the password? Make a new file.
- Did the file and its password get out? Change your Apple ID password (account.apple.com) and revoke BariStore's
  certificate (Options › Apple ID › Certificates).

For the curious: the file is JSON (`baristore_switch`, `kdf`, `iterations`, `salt`, `nonce`, `data`); made by
`src/switch.rs` on the [rootshell](https://github.com/barismd/BariStore/blob/rootshell/src/switch.rs) and
[minis](https://github.com/barismd/BariStore/blob/minis/src/switch.rs) branches, opened by
[`baristore/switch.py`](../baristore/switch.py).
