import datetime
import os
from pathlib import Path
import plistlib
import sys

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
                UIApplicationSceneManifest={"UIApplicationSupportsMultipleScenes": False},
                CFBundleSupportedPlatforms=["iPhoneOS" if sdk == "iphoneos" else "iPhoneSimulator"])
    if sdk == "iphoneos":
        props = dict(ApplicationPath=f"Applications/{dest.name}", CFBundleIdentifier=identifier,
                     CFBundleShortVersionString="1.0", CFBundleVersion="1", Architectures=["arm64"])
        archive = dict(ArchiveVersion=2, CreationDate=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
                       Name=name, SchemeName=name, ApplicationProperties=props)
        (dest.parents[2] / "Info.plist").write_bytes(plistlib.dumps(archive))
(dest / "Info.plist").write_bytes(plistlib.dumps(info))
