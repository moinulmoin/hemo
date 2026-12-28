import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess


def run(*cmd):
    return subprocess.check_output(cmd).decode().strip()


def pack(app, dest):
    run("ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", app, dest)
    return dict(zip_bytes=dest.stat().st_size, installed_bytes=sum(
        p.stat().st_size for p in app.rglob("*") if not p.is_symlink() and p.is_file()))


def symbols(p):
    with p.open("rb") as f:
        assert f.read(4) == b"\xcf\xfa\xed\xfe"
        f.seek(16)
        count, = struct.unpack("<I", f.read(4))
        f.seek(32)
        local = debug = strip_markers = 0
        for _ in range(count):
            pos = f.tell()
            cmd, length = struct.unpack("<II", f.read(8))
            if cmd == 2:
                offset, n, strings, _ = struct.unpack("<IIII", f.read(16))
                f.seek(offset)
                for index, typ, sect, desc, value in struct.iter_unpack("<IBBHQ", f.read(16 * n)):
                    if typ == 0x3c and sect == desc == 0 and value == 0x5614542:
                        f.seek(strings + index)
                        if f.read(15) == b"radr://5614542\0":
                            strip_markers += 1
                            continue
                    debug += bool(typ & 0xe0)
                    local += not typ & 1
            if cmd == 25:
                assert f.read(16).rstrip(b"\x00") != b"__DWARF", p
            f.seek(pos + length)
    return dict(local=local, debug=debug, strip_markers=strip_markers)


def entitlements(app):
    result = subprocess.run(["codesign", "-d", "--entitlements", ":-", app],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        assert b"not signed at all" in result.stderr, result.stderr
    return result.stdout


def sign(app, original=None):
    ent = Path("entitlements.plist")
    ent.write_bytes(entitlements(app) if original is None else original)
    opts = ["--entitlements", ent] if ent.stat().st_size else []
    if opts:
        keys = plistlib.loads(ent.read_bytes())
        if "com.apple.security.get-task-allow" in keys:
            keys.pop("com.apple.security.get-task-allow")
            print("Removing local-build debugger entitlement", app)
            ent.write_bytes(plistlib.dumps(keys))
    run("codesign", "--force", "--sign", "-", *opts, app)
    final = entitlements(app)
    assert not final or not plistlib.loads(final).get("com.apple.security.get-task-allow")
    if opts:
        assert plistlib.loads(final) == keys


def prepare(app, name):
    info = app / "Contents/Info.plist"
    plist = plistlib.loads(info.read_bytes())
    plist["CFBundleIdentifier"] = "org.messagescomparison.v014." + name
    resources = app / "Contents/Resources"
    resources.mkdir(exist_ok=True)
    old_icon = plist.get("CFBundleIconFile")
    if old_icon:
        old = Path(old_icon)
        assert old.name == old_icon
        (resources / old.with_suffix(".icns")).unlink(missing_ok=True)
    plist.pop("CFBundleIconName", None)
    plist["CFBundleIconFile"] = "AppIcon.icns"
    shutil.copyfile("bench/messages/tauri/icons/icon.icns", resources / "AppIcon.icns")
    info.write_bytes(plistlib.dumps(plist))
    if name == "electron":
        assert (resources / "app.asar").exists() and not (resources / "default_app.asar").exists()
        for base in [resources, app / "Contents/Frameworks/Electron Framework.framework/Versions/A/Resources"]:
            for locale in base.glob("*.lproj"):
                if not locale.name.startswith(("en.", "en_", "en-", "Base.")):
                    shutil.rmtree(locale)
        for license in app.parent.glob("LICENSE*"):
            shutil.copy2(license, resources)
    if name == "oneg":
        assert b"APP_AGENT_TOKEN" not in (app / "Contents/MacOS/Messages").read_bytes()
    if name == "flutter":
        old = resources / "Assets.car"
        assets = json.loads(run("xcrun", "assetutil", "--info", old))
        assert all(a.get("Name", "AppIcon") == "AppIcon" or a["Name"].startswith("ZZZZPackedAsset-") for a in assets)
        old.unlink()
    entries = []
    for p in sorted(app.rglob("*"), key=lambda f: -len(f.parts)):
        if p.is_symlink():
            continue
        assert p.suffix not in (".dSYM", ".symbols", ".pdb", ".map", ".debug")
        assert p.name not in ("kernel_blob.bin", "vm_snapshot_data", "isolate_snapshot_data")
        if p.is_dir():
            if p.suffix in (".app", ".framework", ".xpc"):
                sign(p)
            continue
        with p.open("rb") as f:
            header = f.read(4)
            if header not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
                continue
        original = entitlements(p)
        archs = run("lipo", "-archs", p)
        if header != b"\xcf\xfa\xed\xfe":
            run("lipo", p, "-thin", "arm64", "-output", p)
        before = symbols(p)
        if before["debug"] or before["local"]:
            run("strip", "-S", "-x", p)
        sign(p, original)
        after = symbols(p)
        assert not after["local"] and not after["debug"] and run("lipo", "-archs", p) == "arm64", (p, after)
        entries.append(dict(path=str(p.relative_to(app)), original_archs=archs,
                            before=before, after=after, arch="arm64"))
    assert entries
    sign(app)
    run("codesign", "--verify", "--deep", "--strict", app)
    return entries


kit = Path("release-kit")
kit.mkdir()
apps = {p.parent.name: p for p in Path("raw").glob("*/*.app")}
sizes = {k: pack(a, Path(k + ".zip")) for k, a in sorted(apps.items()) if k not in ("asar", "production")}
print("Release packages before normalization", sizes)
tauri = min(("tauri", "tauri-s"), key=lambda k: sizes[k]["zip_bytes"])
report = dict(source="9d3b32e149e65d80155e16d595387595476f2612", release_variants=sizes, apps={})
for name, key in dict(oneg="oneg", tauri=tauri, flutter="split", electron="production").items():
    app = apps[key]
    files = prepare(app, name)
    result = pack(app, kit / (name + ".zip"))
    print(name, key, result, files)
    report["apps"][name] = dict(variant=key, **result, binaries=files)
(kit / "build.json").write_text(json.dumps(report, indent=2) + "\n")
for filename in ("compare.py", "README.md"):
    shutil.copyfile(Path("mac-kit") / filename, kit / filename)
with (kit / "SHA256SUMS").open("w") as f:
    for p in sorted(kit.glob("*")):
        if p.name != "SHA256SUMS":
            print(hashlib.sha256(p.read_bytes()).hexdigest(), " " + p.name, file=f)
