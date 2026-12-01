# BariStore Shortcuts (a-Shell)

Two Shortcuts, made once in the **Shortcuts** app:

- **BariStore** on the Home Screen: one tap opens a-Shell with the store.
- **Refresh all**: one tap refreshes every app BariStore installed, without opening the store.

Both use a-Shell's **Execute Command** action.

## BariStore on the Home Screen

1. Open **Shortcuts** and tap **+**.
2. Add the action **Execute Command** (a-Shell). **Command**: `baristore`
3. Name the Shortcut **BariStore**.
4. Tap the Shortcut's **ⓘ** › **Add to Home Screen**.

Optional, fewer taps: add **Connect LocalDevVPN** (LocalDevVPN) as the first action, then **Wait** 1 second.
LocalDevVPN is then connected before BariStore starts, and you do not have to open LocalDevVPN first.

## Refresh all

Free Apple ID apps last 7 days. This Shortcut renews them all in one tap, and keeps their data.

1. Open **Shortcuts** and tap **+**.
2. Add these three actions, in this order:
   1. **Connect LocalDevVPN** (LocalDevVPN)
   2. **Wait**: 1 second (LocalDevVPN needs a moment to connect)
   3. **Execute Command** (a-Shell). **Command**: `baristore refresh`
3. Name the Shortcut **Refresh all**. Add it to the Home Screen too, or run it from the Shortcuts widget.

a-Shell comes to the front and its terminal shows each step and how it went: "3 apps refreshed for 7 more days", or
what went wrong. Keep a-Shell open until it ends: iOS stops a-Shell when it is not in front. When BariStore is
already running, that BariStore does the refresh and the terminal shows its steps.

Good to know:

- Refresh needs Wi-Fi with LocalDevVPN connected, as installing does: on mobile data the device's services do not
  answer through LocalDevVPN.
- An app signed with BariStore's current certificate only gets new profiles: nothing is downloaded, signed or
  uploaded, and it takes seconds. Others are signed and installed again over themselves, still keeping their data.
- When Apple asks something only you can answer (a certificate to revoke, an App ID to reuse), the refresh
  stops and says so. Open BariStore and tap **Refresh all** in My Apps.
- You can also type `baristore refresh` in a-Shell.

## How the Shortcuts behave

- **Execute Command** runs the command in a-Shell, which comes to the front. When a command already runs in that
  window, a-Shell opens another window for it.
- Tap **BariStore** while BariStore runs: the new window shows the running store's page, and no second BariStore
  starts.
- BariStore runs until you quit it: Options › Quit BariStore, or Return in its window. **Refresh all** ends when the
  refresh does.
