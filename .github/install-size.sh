set -euo pipefail
export PATH="$ANDROID_HOME/build-tools/35.0.0:$ANDROID_HOME/ndk/29.0.14206865/toolchains/llvm/prebuilt/linux-x86_64/bin:$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
export ANDROID_USER_HOME="$RUNNER_TEMP/android-user"
export ANDROID_AVD_HOME="$ANDROID_USER_HOME/avd"
mkdir -p "$ANDROID_AVD_HOME" output
image='system-images;android-35;google_apis;x86_64'
sdkmanager 'platforms;android-35' 'build-tools;35.0.0' 'ndk;29.0.14206865' 'emulator' "$image" </dev/null > "$RUNNER_TEMP/sdk.log"
! grep -Ei 'accept\?|not accepted|review licenses' "$RUNNER_TEMP/sdk.log" || exit 1
avdmanager create avd -n notes -k "$image" --device pixel_6 <<< no
sudo chown "$(id -u)" /dev/kvm
emulator -avd notes -no-window -no-audio -no-boot-anim -no-snapshot -accel on -gpu swiftshader -feature Vulkan > "$RUNNER_TEMP/emu.log" 2>&1 &
pid=$!
trap 'kill "$pid" || true' EXIT
export STORE_PASS=$(openssl rand -hex 20)
keytool -genkeypair -alias notes -keystore "$RUNNER_TEMP/normalized" -storepass:env STORE_PASS -keyalg RSA -dname CN=Notes
for app in inputs/*; do
    name=$(basename "$app")
    python3 .github/pack.py "$app/app.apk"
    zipalign -P 16 -f 4 raw.apk aligned.apk
    apk="output/$name.apk"
    apksigner sign --ks "$RUNNER_TEMP/normalized" --ks-pass env:STORE_PASS --min-sdk-version 28 --v1-signing-enabled false --v4-signing-enabled false --out "$apk" aligned.apk
    apksigner verify --min-sdk-version 28 "$apk"
    zipalign -c -P 16 4 "$apk"
    aapt2 dump xmltree --file AndroidManifest.xml "$apk" | grep -E 'extractNativeLibs|debuggable' || true
done
for _ in {1..180}; do
    kill -0 "$pid"
    [[ $(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true) == 1 ]] && break
    sleep 2
done
adb root
adb wait-for-device
adb shell getprop ro.product.cpu.abilist
for apk in output/*.apk; do
    package=$(apkanalyzer manifest application-id "$apk")
    adb install --no-streaming "$apk"
    path=$(adb shell pm path "$package" | tr -d '\r' | cut -d: -f2)
    [[ $path == /data/app/*/base.apk ]]
    echo "$package" >> output/install.txt
    adb shell du -ak "${path%/*}" >> output/install.txt
done
