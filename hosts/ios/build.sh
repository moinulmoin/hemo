set -euo pipefail
root=$PWD
cp hosts/ios/Apple.m "$APP_DEST/"
cd "$APP_DEST"
printf 'namespace %s\nfn app_title() -> str { "%s" }\n' "$APP_NAMESPACE" "$APP_NAME" > meta.blood
if [[ $APP_MODE == dev ]]; then
    printf 'fn apple_dev() -> bool { true }\n' >> meta.blood
    cp "$root/hosts/ios/Agent.h" .
    printf '#define APP_DEV 1\n' > Dev.m
    cat Apple.m >> Dev.m
    mv Dev.m Apple.m
else
    printf 'fn apple_dev() -> bool { false }\n' >> meta.blood
    printf 'fn agent_resolve(_s: State, _id: ui.Id) -> str { "" }\n' >> meta.blood
fi
if [[ -n ${APP_HOT_HOST:-} ]]; then
    export MACOSX_DEPLOYMENT_TARGET=15.0
    { printf '#define APP_RELOAD 1\n'; cat Apple.m; } > "$APP_HOT_HOST/Apple.m"
    cp Agent.h "$APP_HOT_HOST/"
    exec bash "$root/tools/reload"
fi
bash "$root/tools/lock"
build_app() {
    if [[ $APP_MODE == release ]]; then set -- --opt z "$@"; else set -- --dev "$@"; fi
    blood build "$APP_NAMESPACE.main" "$@"
}
bundle="$APP_NAME.app"
if [[ $APP_TARGET == macos ]]; then
    export MACOSX_DEPLOYMENT_TARGET=15.0
    mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
    build_app -o "$bundle/Contents/MacOS/$APP_NAME"
    if [[ $APP_MODE == release ]]; then strip -x "$bundle/Contents/MacOS/$APP_NAME"; fi
    python3 "$root/hosts/ios/plist.py" macos "$bundle/Contents"
    codesign --force --sign - "$bundle"
    if [[ $APP_MODE == release ]]; then
        if grep -aq APP_AGENT_TOKEN "$bundle/Contents/MacOS/$APP_NAME"; then exit 1; fi
        mkdir disk
        cp -R "$bundle" disk/
        ln -s /Applications disk/Applications
        hdiutil create -ov -fs HFS+ -srcfolder disk -volname "$APP_NAME" "$APP_NAME.dmg"
    fi
    exit
fi
build_ios() {
    local sdk=$1 target=$2 triple=$3 dir=$4
    mkdir -p "$dir"
    build_app --emit staticlib --target "$target" --emit-header BloodApp.h -o libapp.a
    xcrun --sdk "$sdk" clang -target "$triple" -std=c23 -fobjc-arc -I. -I../pkg/ui -Wl,-dead_strip \
        "$clang_opt" \
        Apple.m storage.c apple_device.m ../pkg/ui/ios/BloodViewController.m ../pkg/ui/mac/metal_mac.m libapp.a \
        -framework UIKit -framework Foundation -framework Metal -framework QuartzCore -framework CoreText \
        -framework CoreGraphics -framework ImageIO -framework UniformTypeIdentifiers -framework CoreVideo \
        -framework IOSurface -o "$dir/$APP_NAME"
    if [[ $APP_MODE == release ]]; then strip -x "$dir/$APP_NAME"; fi
    python3 "$root/hosts/ios/plist.py" "$sdk" "$dir"
    if [[ $APP_MODE == release ]] && grep -aq APP_AGENT_TOKEN "$dir/$APP_NAME"; then exit 1; fi
}
clang_opt=-O0
if [[ $APP_MODE == release ]]; then clang_opt=-Oz; fi
build_ios iphonesimulator ios-sim-arm64 arm64-apple-ios17.4-simulator "$bundle"
codesign --force --sign - "$bundle"
if [[ $APP_MODE == release ]]; then
    build_ios iphoneos ios-arm64 arm64-apple-ios17.4 "$APP_NAME.xcarchive/Products/Applications/$bundle"
fi
