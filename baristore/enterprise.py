"""Signing with a certificate of the user's own instead of an Apple ID
(setup's "Use an enterprise certificate", owner, 1.2.4-alpha.2): a .p12 (its
certificate and key) and the .mobileprovision made for it, usually an
enterprise (in-house) profile for every device and every App ID of the team
(`TEAM.*`). Nothing is asked of Apple: the profile gives the team, the
entitlements and how long the apps last, so there is nothing to refresh until
it expires. Kept in ~/Documents/.baristore/enterprise/, readable by this app
only."""

import datetime
import os
import time

from . import crypto, der, icons, state
from .log import line as log
from .sign import bundle, codesign, p12

DIR = "enterprise"


class EnterpriseError(Exception):
    pass


class Enterprise:
    def __init__(self, cert_der, key, profile):
        self.cert_der, self.key, self.profile = cert_der, key, profile
        self.plist = bundle.profile_plist(profile)
        teams = self.plist.get("TeamIdentifier")
        self.team = teams[0] if isinstance(teams, list) and teams and isinstance(teams[0], str) else ""
        self.team_name = self.plist.get("TeamName") if isinstance(self.plist.get("TeamName"), str) else self.team
        self.expires = _unix(self.plist.get("ExpirationDate"))
        ents = self.plist.get("Entitlements")
        self.entitlements = dict(ents) if isinstance(ents, dict) else {}
        app_id = self.entitlements.get("application-identifier")
        prefix = self.team + "."
        self.app_id = app_id[len(prefix):] if isinstance(app_id, str) and app_id.startswith(prefix) else "*"
        self.info = der.cert_info(cert_der)
        self.name = der.name_value(self.info.subject, "2.5.4.3") or "certificate"
        self.serial = self.info.serial.hex()

    def one_app(self):
        """A profile for one App ID (not `TEAM.*` or `TEAM.prefix.*`) signs
        one app: iOS keeps one app per identifier."""
        return not self.app_id.endswith("*")

    def json(self):
        return {"name": self.name, "team": self.team, "team_name": self.team_name, "app_id": self.app_id,
                "expires": min(x for x in (self.expires, self.info.not_after) if x) if self.expires else 0}


def _unix(v):
    if isinstance(v, datetime.datetime):
        return int(v.replace(tzinfo=v.tzinfo or datetime.timezone.utc).timestamp())
    return 0


def _path(name):
    return os.path.join(state.path(DIR), name)


def load():
    """The certificate and profile in use, or None (an Apple ID signs)."""
    try:
        with open(_path("cert.der"), "rb") as f:
            cert = f.read()
        with open(_path("key.der"), "rb") as f:
            key = crypto.rsa_from_der(f.read())
        with open(_path("profile.mobileprovision"), "rb") as f:
            profile = f.read()
        return Enterprise(cert, key, profile)
    except (OSError, ValueError, bundle.BundleError):
        return None


def save(p12_data, password, profile, udid):
    """Checks the .p12 and the profile belong together, are not expired and
    cover this device, then keeps them; the Enterprise."""
    try:
        cert, key = p12.open_p12(p12_data, password)
    except p12.P12Error as e:
        raise EnterpriseError("The .p12 does not open with that password (%s)." % e)
    try:
        ent = Enterprise(cert, key, profile)
    except (ValueError, bundle.BundleError) as e:
        raise EnterpriseError("That is not a provisioning profile (%s)." % e)
    listed = ent.plist.get("DeveloperCertificates")
    if not isinstance(listed, list) or not any(bytes(c) == cert for c in listed if isinstance(c, (bytes, bytearray))):
        raise EnterpriseError("The profile was not made for this certificate.")
    now = time.time()
    if ent.expires and ent.expires < now:
        raise EnterpriseError("The profile has expired.")
    if ent.info.not_after and ent.info.not_after < now:
        raise EnterpriseError("The certificate has expired.")
    devices = ent.plist.get("ProvisionedDevices")
    if ent.plist.get("ProvisionsAllDevices") is not True and not (isinstance(devices, list) and udid in devices):
        raise EnterpriseError("The profile does not include this device.")
    if not ent.team:
        raise EnterpriseError("The profile names no team.")
    os.makedirs(state.path(DIR), exist_ok=True)
    state.write_private(_path("cert.der"), cert)
    state.write_private(_path("key.der"), crypto.rsa_to_der(key))
    state.write_private(_path("profile.mobileprovision"), profile)
    log("enterprise: %s (team %s, App ID %s) in use" % (ent.name, ent.team, ent.app_id))
    return ent


def forget():
    state.remove_tree(state.path(DIR))


def replaced(ent, original_id, entries, list_apps):
    """The app an install of `original_id` would replace on the device (its
    place and its data), by name, or None: with a profile for one App ID,
    the one under it unless BariStore installed it from the same app.
    `list_apps` lists the device's apps (services.installed_apps)."""
    if not ent.one_app():
        return None
    there = next((a for a in list_apps() if a.get("CFBundleIdentifier") == ent.app_id), None)
    if there is None:
        return None
    known = next((e for e in entries if e.bundle_id == ent.app_id), None)
    if known is not None:
        return None if known.original_id == original_id else known.name
    name = there.get("CFBundleDisplayName") or there.get("CFBundleName")
    return name if isinstance(name, str) and name else ent.app_id


def prepare_and_sign(ent, ipa_path, opts, previous, status, progress):
    """install.prepare_and_sign for the enterprise certificate: the same
    reading and signing, every bundle with the one profile and its
    entitlements. A profile for `TEAM.*` takes BariStore's usual identifiers
    (the original with the team appended, so no store app is replaced), one
    for `TEAM.prefix.*` the same under its prefix; one for a single App ID
    gives the app that identifier (`replaced` says which app goes), and its
    extensions, which that profile cannot sign, are removed."""
    from . import install
    status("Reading the app")
    shown = [-1]

    def reading(done, total):
        pct = done * 100 // max(total, 1)
        if pct != shown[0]:
            shown[0] = pct
            progress("Reading the app", pct)

    ipa = bundle.Ipa(ipa_path, reading)
    if opts.remove_extensions or ent.one_app():
        log("install: removed %d extension files" % ipa.drop_extensions())
    if opts.copy:
        bundle.livecontainer_copy(ipa, opts.copy, ent.team)
    main = ipa.main_app()
    if opts.icon:
        picture = icons.custom_icon(opts.icon)
        if picture is None:
            raise install.InstallError("The icon you chose is gone: choose it again.")
        try:
            bundle.replace_icon(ipa, main, picture)
        except ValueError as e:
            raise install.InstallError("the icon cannot be used: %s" % e)
    apps = sorted((b for b in ipa.bundles() if b.kind != bundle.FRAMEWORK), key=lambda b: b.depth())
    if ent.one_app():
        main_new = ent.app_id
    elif previous and (previous[1].get(main.dir) or previous[0]).startswith(ent.app_id[:-1]):
        main_new = previous[1].get(main.dir) or previous[0]
    else:
        main_new = ent.app_id[:-1] + install.new_identifier(main.id, ent.team)
    ids = install.identifiers(apps, main, main_new, previous[1] if previous else None)
    plan_bundles = {}
    for b in apps:
        entitlements = dict(ent.entitlements)
        entitlements["application-identifier"] = "%s.%s" % (ent.team, ids[b.dir])
        entitlements["com.apple.developer.team-identifier"] = ent.team
        plan_bundles[b.dir] = bundle.Signing(ids[b.dir], ent.profile, entitlements)
    try:
        chain = install.chain_for(ent.info)
    except install.InstallError:
        log("enterprise: the certificate's issuer is no Apple CA BariStore knows; signing without a chain")
        chain = []
    plan = bundle.Plan(codesign.Identity(ent.cert_der, chain, ent.key, ent.team, ent.name), plan_bundles, {}, [])
    status("Signing")
    started = time.monotonic()
    kind = "" if opts.copy else install.kind_for(main.id, install.has_sidestore_framework(ipa))
    packing = bundle.sign(ipa, plan, install.signed_path(),
                          lambda n, t: progress("Signing %d of %d" % (n, t), n * 100 // max(t, 1)))
    status("Packing the app")
    size = ipa.write(packing)
    log("install: signed with the enterprise certificate and packed in %.1f s" % (time.monotonic() - started))
    memory = ent.entitlements.get(install.INCREASED_MEMORY) is True
    return install.Prepared(install.signed_path(), size, ids[main.dir], ent.json()["expires"], main.version, ids,
                            memory, kind, ent.serial)
