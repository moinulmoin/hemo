import datetime
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile


def icon(source, dest, sdk):
    with tempfile.TemporaryDirectory() as work:
        if sdk == "macos":
            icons = Path(work) / "AppIcon.iconset"
            icons.mkdir()
            for size in (16, 32, 128, 256, 512):
                for scale in (1, 2):
                    pixels = str(size * scale)
                    output = icons / f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
                    subprocess.run(["sips", "-z", pixels, pixels, source, "--out", output],
                                   stdout=subprocess.DEVNULL, check=True)
            subprocess.run(["iconutil", "-c", "icns", icons, "-o", dest / "Resources/AppIcon.icns"], check=True)
            return dict(CFBundleIconFile="AppIcon.icns")
        catalog = Path(work) / "Images.xcassets"
        icons = catalog / "AppIcon.appiconset"
        icons.mkdir(parents=True)
        metadata = dict(info=dict(author="xcode", version=1))
        (catalog / "Contents.json").write_text(json.dumps(metadata))
        metadata["images"] = [dict(filename="icon.png", idiom="universal", platform="ios", size="1024x1024")]
        (icons / "Contents.json").write_text(json.dumps(metadata))
        subprocess.run(["sips", "-z", "1024", "1024", source, "--out", icons / "icon.png"],
                       stdout=subprocess.DEVNULL, check=True)
        partial = Path(work) / "icons.plist"
        subprocess.run(["xcrun", "actool", catalog, "--compile", dest, "--platform", sdk, "--target-device",
                        "iphone", "--minimum-deployment-target", "17.4", "--app-icon", "AppIcon",
                        "--output-partial-info-plist", partial], check=True)
        return plistlib.loads(partial.read_bytes())

sdk, directory = sys.argv[1:]
dest = Path(directory)
name, identifier = os.environ["APP_NAME"], os.environ["APP_ID"]
info = dict(CFBundleIdentifier=identifier, CFBundleName=name, CFBundleDisplayName=name,
            CFBundleExecutable=name, CFBundleVersion="1", CFBundleShortVersionString="1.0",
            CFBundlePackageType="APPL", CFBundleInfoDictionaryVersion="6.0")
if sdk == "macos":
    info.update(LSMinimumSystemVersion="15.0", NSHighResolutionCapable=True)
else:
    info.update(MinimumOSVersion="17.4", UIDeviceFamily=[1], UILaunchScreen={},
                LSRequiresIPhoneOS=True, DTPlatformName=sdk,
                UIApplicationSceneManifest={"UIApplicationSupportsMultipleScenes": False},
                CFBundleSupportedPlatforms=["iPhoneOS" if sdk == "iphoneos" else "iPhoneSimulator"])
    if sdk == "iphoneos":
        props = dict(ApplicationPath=f"Applications/{dest.name}", CFBundleIdentifier=identifier,
                     CFBundleShortVersionString="1.0", CFBundleVersion="1", Architectures=["arm64"])
        archive = dict(ArchiveVersion=2, CreationDate=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
                       Name=name, SchemeName=name, ApplicationProperties=props)
        (dest.parents[2] / "Info.plist").write_bytes(plistlib.dumps(archive))
if os.environ.get("APP_ICON"):
    info.update(icon(os.environ["APP_ICON"], dest.resolve(), sdk))
(dest / "Info.plist").write_bytes(plistlib.dumps(info))
