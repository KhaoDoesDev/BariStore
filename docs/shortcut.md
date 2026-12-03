# BariStore Shortcuts (a-Shell, a-Shell mini)

Made once in the **Shortcuts** app with a-Shell's **Execute Command** action. BariStore shows the same steps in
Options › About › Shortcuts, with each command ready to copy.

- [BariStore on the Home Screen](#baristore-on-the-home-screen): one tap opens the store.
- [Refresh all](#refresh-all): renews every app, in the background too.
- [Refresh by itself](#refresh-by-itself): an automation runs Refresh all for you.
- [Open an app with JIT](#open-an-app-with-jit): one tap starts an app with JIT.

Execute Command's **Show More** has **Open the app to execute the commands?**: **Yes** opens a-Shell, **No** runs
the command in the background and gives its output to the Shortcut.

## BariStore on the Home Screen

1. **Connect LocalDevVPN** (LocalDevVPN). Optional: LocalDevVPN then needs no tap.
2. **Wait**: 1 second (with step 1).
3. **Execute Command** (a-Shell): `baristore`, Open the app: **Yes**.

Name it **BariStore**, then ⓘ › **Add to Home Screen**. While BariStore runs, it shows the running store.

## Refresh all

Free Apple ID apps last 7 days. This renews them all in one tap and keeps their data.

1. **Connect LocalDevVPN** (LocalDevVPN)
2. **Wait**: 3 seconds
3. **Execute Command** (a-Shell): `baristore refresh`, Open the app: **No**
4. **Show Result**: optional, shows BariStore's answer.

It answers in one line: "All apps are refreshed for 7 more days.", or why not.

- Refresh needs Wi-Fi with LocalDevVPN connected, as installing does.
- It takes seconds: only the profiles are renewed. An app signed with another certificate is signed and installed
  again, keeping its data; Open the app: Yes suits that better, as the background has less memory and time.
- When Apple asks something only you can answer (a certificate to revoke, an App ID to reuse), the refresh stops
  and says so. Open BariStore and tap **Refresh all** in My Apps.

## Refresh by itself

Make the Refresh all Shortcut first. Then **Shortcuts › Automation › New Automation**:

1. **When**: Time of Day, Daily (or When Charger Is Connected). Choose **Run Immediately**.
2. **Get Network Details**: Network Wi-Fi, Detail Network Name.
3. **If** Network Details **has any value**: off Wi-Fi it does nothing.
4. Inside the If: **Run Shortcut**: Refresh all.

Once a day keeps 7-day apps going.

## Open an app with JIT

1. **Connect LocalDevVPN** (LocalDevVPN)
2. **Wait**: 3 seconds
3. **Execute Command** (a-Shell): `baristore openjit` and the app's identifier, Open the app: **Yes**. For example
   `baristore openjit com.kdt.livecontainer.ABCDE12345`; Options › About › Shortcuts › Open with JIT gives it for
   each app.

Name it after the app, then ⓘ › **Add to Home Screen**.

- JIT needs Wi-Fi with LocalDevVPN connected, as installing does.
- The app starts with JIT at once. On a device with TXM (iOS 26 on newer devices, every device from iOS 27) the app
  asks a-Shell for its JIT memory as it runs: leave a-Shell in the background (silent audio keeps it running) until
  you are done with the app.
- The JIT script (universal, legacy, geode, macios or detach, as in StikDebug) is chosen in My Apps › the app › JIT
  script, or given after the identifier: `baristore openjit APP universal`.
