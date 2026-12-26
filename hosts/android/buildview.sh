#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
U=${1:?pass path to v0.0.24/pkg/ui}
S=${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/android-sdk}}
export ANDROID_NDK_HOME=${ANDROID_NDK_HOME:-$S/ndk/29.0.14206865}
B=$S/build-tools/35.0.0
J=$S/platforms/android-35/android.jar
export APP_MODE=${APP_MODE:-$(basename "$(dirname "$PWD")")}
rm -rf classes stage res
rm -f view.apk
mkdir -p android mac stage/lib/arm64-v8a classes
cp -r "$U"/android/{host,AndroidApp.h} android/
cp "$U"/{ui_host_abi.h,ui_host_abi_gen.h,ui_clips.h,ui_icons.h} .
cp "$U"/mac/ui_types.h mac/
python3 manifest.py
if [[ $APP_MODE == dev ]]; then
    store=${ANDROID_DEBUG_KEYSTORE:-$HOME/.android/debug.keystore}
    if [[ ! -f $store ]]; then
        mkdir -p "$(dirname "$store")"
        (umask 077; keytool -genkeypair -keystore "$store" -storepass android -keypass android \
            -alias androiddebugkey -keyalg RSA -validity 10000 -dname CN=Debug)
    fi
    signing=(--ks "$store" --ks-pass pass:android --ks-key-alias androiddebugkey)
else
    : "${ANDROID_KEYSTORE:?SigningRequired: supply absolute keystore path}"
    : "${ANDROID_KEY_ALIAS:?SigningRequired: supply key alias}"
    : "${ANDROID_STORE_PASSWORD:?SigningRequired: supply keystore password}"
    signing=(--ks "$ANDROID_KEYSTORE" --ks-key-alias "$ANDROID_KEY_ALIAS" --ks-pass env:ANDROID_STORE_PASSWORD)
    if [[ -n ${ANDROID_KEY_PASSWORD:-} ]]; then signing+=(--key-pass env:ANDROID_KEY_PASSWORD); fi
fi
if [[ -n ${APP_LOCK:-} ]]; then bash "$APP_LOCK"; else blood pkg lock; fi
javac -source 17 -target 17 -cp "$J" -d classes ./*.java "$U"/android/java/org/bloodlang/ui/*.java
"$B/d8" --lib "$J" --min-api 28 --output stage $(find classes -name '*.class')
if [[ $APP_MODE == release ]]; then
    blood build "${APP_NAMESPACE:-notes}.main" --opt z --emit cdylib --target android-arm64 -o libnotes.so
    "$ANDROID_NDK_HOME"/toolchains/llvm/prebuilt/*/bin/llvm-strip --strip-unneeded libnotes.so
else
    blood build "${APP_NAMESPACE:-notes}.main" --dev --emit cdylib --target android-arm64 -o libnotes.so
fi
cp libnotes.so stage/lib/arm64-v8a/
resources=()
if [[ -d res ]]; then
    "$B/aapt2" compile --dir res -o resources.zip
    resources+=(resources.zip)
fi
"$B/aapt2" link -o u.apk --manifest AndroidManifest.xml -I "$J" "${resources[@]}"
(cd stage && zip -q ../u.apk classes.dex && zip -q -0 ../u.apk lib/arm64-v8a/libnotes.so)
"$B/zipalign" -P 16 -f 4 u.apk a.apk
"$B/apksigner" sign "${signing[@]}" --out view.apk a.apk
"$B/apksigner" verify view.apk
"$B/zipalign" -c -P 16 4 view.apk
if [[ $APP_MODE == release ]]; then
    for entry in AndroidManifest.xml classes.dex lib/arm64-v8a/libnotes.so; do
        if unzip -p view.apk "$entry" | LC_ALL=C grep -aE 'app/notes/Agent|android_agent_(draft|write)|APP_AGENT_TOKEN|NativeAgent' >/dev/null; then
            echo "ReleaseViolation: development code in $entry" >&2
            exit 1
        fi
    done
    "$B/aapt2" dump xmltree --file AndroidManifest.xml view.apk > packaged-manifest.txt
    if grep -E 'android:debuggable.*=true|E: instrumentation' packaged-manifest.txt >/dev/null; then
        echo "ReleaseViolation: development manifest" >&2
        exit 1
    fi
fi
ls -l view.apk
