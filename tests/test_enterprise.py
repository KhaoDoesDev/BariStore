"""Signing with an enterprise certificate (no Apple ID): the .p12 and its
profile are checked (password, the profile names the certificate, not
expired, this device), kept, and an app with an extension is signed with the
profile's entitlements under BariStore's identifiers. A profile for one App
ID signs one app: installing another asks before it replaces the one there
(1.3.1 replaced it without a word).

    python3 -I tests/test_enterprise.py"""

import datetime
import os
import plistlib
import sys
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import helpers  # noqa: E402
from baristore import app as app_mod, enterprise, install  # noqa: E402
from baristore.device import services  # noqa: E402
from baristore.sign import bundle, p12  # noqa: E402

UDID = "00008110-000A1B2C3D4E5F60"


def profile(cert, **change):
    d = {"TeamIdentifier": ["ENTTEAM123"], "TeamName": "Example Corp", "ProvisionsAllDevices": True,
         "DeveloperCertificates": [cert], "ExpirationDate": datetime.datetime.now(datetime.timezone.utc)
         + datetime.timedelta(days=300),
         "Entitlements": {"application-identifier": "ENTTEAM123.*", "keychain-access-groups": ["ENTTEAM123.*"],
                          "get-task-allow": False, "com.apple.developer.team-identifier": "ENTTEAM123"}}
    d.update(change)
    # A .mobileprovision is CMS around this plist; BariStore reads the plist from inside.
    return b"\x30\x80" + plistlib.dumps(d) + b"\x00\x00"


class Enterprise(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ident, _, _ = helpers.identity()
        cls.cert, cls.key = ident.leaf, ident.key
        cls.p12 = p12.pkcs12(cls.cert, cls.key, "secret", "Test")

    def tearDown(self):
        enterprise.forget()

    def test_refused(self):
        other, _, _ = helpers.identity()
        cases = [("wrong", profile(self.cert), "does not open"),
                 ("secret", profile(other.leaf), "not made for this certificate"),
                 ("secret", profile(self.cert, ExpirationDate=datetime.datetime(2020, 1, 1)), "expired"),
                 ("secret", profile(self.cert, ProvisionsAllDevices=False, ProvisionedDevices=["other"]),
                  "does not include this device"),
                 ("secret", b"not a profile", "not a provisioning profile")]
        for password, prof, words in cases:
            with self.assertRaises(enterprise.EnterpriseError) as e:
                enterprise.save(self.p12, password, prof, UDID)
            self.assertIn(words, str(e.exception))
        self.assertIsNone(enterprise.load())
        # A profile that lists this device is fine.
        enterprise.save(self.p12, "secret", profile(self.cert, ProvisionsAllDevices=False,
                                                    ProvisionedDevices=[UDID]), UDID)

    def test_kept_and_signs(self):
        ent = enterprise.save(self.p12, "secret", profile(self.cert), UDID)
        again = enterprise.load()
        self.assertEqual((again.team, again.team_name, again.app_id), ("ENTTEAM123", "Example Corp", "*"))
        self.assertGreater(again.json()["expires"], 0)
        self.assertEqual(oct(os.stat(os.path.join(helpers.os.environ["BARISTORE_HOME"], "enterprise",
                                                  "key.der")).st_mode & 0o777), "0o600")
        info = lambda id_, exe: plistlib.dumps({"CFBundleIdentifier": id_, "CFBundleExecutable": exe,
                                                "CFBundleShortVersionString": "1.0"})
        src = os.path.join(helpers.scratch("ent"), "a.ipa")
        helpers.make_ipa(src, [("Payload/A.app/Info.plist", info("com.a", "A"), 0o644),
                               ("Payload/A.app/A", helpers.macho(0x8000), 0o755),
                               ("Payload/A.app/PlugIns/W.appex/Info.plist", info("com.a.widget", "W"), 0o644),
                               ("Payload/A.app/PlugIns/W.appex/W", helpers.macho(0x8000), 0o755)])
        prepared = enterprise.prepare_and_sign(again, src, install.Options(False, False, ""), None,
                                               lambda s: None, lambda s, p: None)
        self.assertEqual(prepared.main_id, "com.a.ENTTEAM123")
        self.assertEqual(prepared.ids["Payload/A.app/PlugIns/W.appex"], "com.a.ENTTEAM123.widget")
        self.assertEqual(prepared.cert_serial, ent.serial)
        with zipfile.ZipFile(prepared.path) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("Payload/A.app/embedded.mobileprovision", z.namelist())
            plist = plistlib.loads(z.read("Payload/A.app/PlugIns/W.appex/Info.plist"))
            self.assertEqual(plist["CFBundleIdentifier"], "com.a.ENTTEAM123.widget")
            binary = z.read("Payload/A.app/A")
        ents = helpers.blob_at(binary, 5)
        self.assertIn(b"ENTTEAM123.com.a.ENTTEAM123", ents)
        self.assertIn(b"keychain-access-groups", ents)

    def test_one_app_id_profile(self):
        ent = enterprise.save(self.p12, "secret", profile(self.cert, Entitlements={
            "application-identifier": "ENTTEAM123.com.example.one"}), UDID)
        self.assertEqual(ent.app_id, "com.example.one")
        info = lambda id_, exe: plistlib.dumps({"CFBundleIdentifier": id_, "CFBundleExecutable": exe})
        src = os.path.join(helpers.scratch("ent1"), "a.ipa")
        helpers.make_ipa(src, [("Payload/A.app/Info.plist", info("com.a", "A"), 0o644),
                               ("Payload/A.app/A", helpers.macho(0x8000), 0o755),
                               ("Payload/A.app/PlugIns/W.appex/Info.plist", info("com.a.widget", "W"), 0o644),
                               ("Payload/A.app/PlugIns/W.appex/W", helpers.macho(0x8000), 0o755)])
        prepared = enterprise.prepare_and_sign(ent, src, install.Options(False, False, ""), None,
                                               lambda s: None, lambda s, p: None)
        self.assertEqual(prepared.main_id, "com.example.one")
        with zipfile.ZipFile(prepared.path) as z:
            self.assertFalse(any("PlugIns" in n for n in z.namelist()), "that profile cannot sign extensions")
        self.assertEqual(bundle.peek(prepared.path).id, "com.example.one")


    def test_prefix_profile(self):
        ent = enterprise.save(self.p12, "secret", profile(self.cert, Entitlements={
            "application-identifier": "ENTTEAM123.com.example.*"}), UDID)
        self.assertFalse(ent.one_app())
        prepared = enterprise.prepare_and_sign(ent, app_ipa("com.a", "A"), install.Options(False, False, ""), None,
                                               lambda s: None, lambda s, p: None)
        self.assertEqual(prepared.main_id, "com.example.com.a.ENTTEAM123")

    def test_one_app_asks_before_replacing(self):
        device = {}                      # identifier -> name: iOS keeps one app per identifier
        real = services.install, services.installed_apps
        self.addCleanup(lambda: (setattr(services, "install", real[0]), setattr(services, "installed_apps", real[1]),
                                 install.save_installed([])))
        services.install = lambda session, path, status: device.__setitem__(bundle.peek(path).id,
                                                                            bundle.peek(path).name)
        services.installed_apps = lambda session: [{"CFBundleIdentifier": k, "CFBundleName": v}
                                                   for k, v in device.items()]
        store, asked = app_mod.App(), []
        store.ask = lambda kind, title, message, options: asked.append((title, message)) or answer[0]
        answer = ["Cancel"]

        def put(id_, name):
            ent = enterprise.load()
            job = app_mod.Job(None, None, None, UDID, "device", ent)
            job.team = type("Team", (), {"id": ent.team, "name": ent.team_name})()
            entry = install.Installed(original_id=id_, name=name, version="1.0", ipa_path="x")
            return store.sign_and_install(job, app_ipa(id_, name), install.Options(False, False, ""),
                                          install.Reuse(), entry)

        enterprise.save(self.p12, "secret", profile(self.cert, Entitlements={
            "application-identifier": "ENTTEAM123.app.one"}), UDID)
        self.assertIn("First trust Example Corp", put("com.a", "A"))
        self.assertEqual(asked, [])
        with self.assertRaises(app_mod.TaskError) as e:
            put("com.b", "B")
        self.assertEqual(str(e.exception), "Cancelled: A stays.")
        self.assertEqual(asked, [("Replace A?", "This certificate signs one app only. B replaces A and gets its data.")])
        self.assertEqual(device, {"app.one": "A"})
        answer[0] = "Replace"
        done = put("com.b", "B")
        self.assertNotIn("First trust", done, "the certificate is trusted already")
        self.assertEqual(device, {"app.one": "B"})
        self.assertEqual([(x.name, x.bundle_id) for x in install.installed()], [("B", "app.one")])
        asked.clear()
        put("com.b", "B")                # the same app again: nothing to ask
        self.assertEqual(asked, [])
        # A profile for every App ID: each app its own identifier, nothing asked.
        enterprise.save(self.p12, "secret", profile(self.cert), UDID)
        put("com.c", "C")
        self.assertEqual(asked, [])
        self.assertEqual(device, {"app.one": "B", "com.c.ENTTEAM123": "C"})


def app_ipa(id_, name):
    src = os.path.join(helpers.scratch("ent-" + name), name + ".ipa")
    info = plistlib.dumps({"CFBundleIdentifier": id_, "CFBundleExecutable": name, "CFBundleName": name,
                           "CFBundleShortVersionString": "1.0"})
    helpers.make_ipa(src, [("Payload/%s.app/Info.plist" % name, info, 0o644),
                           ("Payload/%s.app/%s" % (name, name), helpers.macho(0x8000), 0o755)])
    return src


if __name__ == "__main__":
    unittest.main()
