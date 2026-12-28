set -euo pipefail
export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$ANDROID_HOME/build-tools/35.0.0:$PATH"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/29.0.14206865"
export ANDROID_USER_HOME="$RUNNER_TEMP/android-user"
export ANDROID_AVD_HOME="$ANDROID_USER_HOME/avd"
mkdir -p "$ANDROID_AVD_HOME" results apks
image='system-images;android-35;google_apis;x86_64'
sdkmanager 'platforms;android-35' 'build-tools;35.0.0' 'ndk;29.0.14206865' 'emulator' "$image" </dev/null > "$RUNNER_TEMP/sdk.log"
if grep -Ei 'accept\?|not accepted|review licenses' "$RUNNER_TEMP/sdk.log"; then exit 1; fi
avdmanager create avd -n notes -k "$image" --device pixel_6 <<< no
emulator -list-avds | grep -Fx notes
sudo chown "$(id -u)" /dev/kvm
emulator -avd notes -no-window -no-audio -no-boot-anim -no-snapshot -accel on -gpu swiftshader -feature Vulkan > "$RUNNER_TEMP/emu.log" 2>&1 &
pid=$!
trap 'kill "$pid" || true' EXIT
export ANDROID_KEY_ALIAS=sample ANDROID_KEYSTORE="$RUNNER_TEMP/key"
ANDROID_STORE_PASSWORD=$(openssl rand -hex 20)
export ANDROID_STORE_PASSWORD
keytool -genkeypair -alias sample -keystore "$ANDROID_KEYSTORE" -storepass:env ANDROID_STORE_PASSWORD -keyalg RSA -dname CN=Sample
export DIAG="$PWD/.github/launch"
"$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/x86_64-linux-android28-clang" -Os "$DIAG/clock.c" -o "$RUNNER_TEMP/clock"
python3 - <<'PY'
from pathlib import Path
for root in (Path('.'),Path('candidate')):
    p=root/'hosts/android/manifest.py'
    before='identifier = os.environ.get("APP_ID", "app.notes")'
    s=p.read_text()
    assert s.count(before)==1
    p.write_text(s.replace(before,'''identifier = "org.launch." + os.environ["RUN"]'''))
PY
for run in base editor; do
    repo=.
    if [[ $run == editor ]]; then repo=candidate; fi
    RUN=$run "$repo/tools/build" android release examples/notes
    cp "$repo/.oneg/android/release/notes/view.apk" "apks/$run.apk"
    sha256sum "$repo"/.oneg/android/release/notes/{libnotes.so,stage/classes.dex}
    RUN=${run}blank "$repo/tools/build" android release tools/blank
    cp "$repo/.oneg/android/release/hello/view.apk" "apks/${run}blank.apk"
    sha256sum "$repo"/.oneg/android/release/hello/{libnotes.so,stage/classes.dex}
done
for _ in {1..180}; do
    kill -0 "$pid"
    if [[ $(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true) == 1 ]]; then
        adb shell getprop ro.product.cpu.abilist
        adb shell wm size 720x1440
        adb shell wm density 280
        for scale in window_animation_scale transition_animation_scale animator_duration_scale; do
            adb shell settings put global "$scale" 0
        done
        adb shell wm dismiss-keyguard
        for apk in apks/*.apk; do adb install --no-streaming "$apk"; done
        adb push "$RUNNER_TEMP/clock" /data/local/tmp/launch-clock
        adb shell chmod 755 /data/local/tmp/launch-clock
        python3 -u "$DIAG/pixels.py"
        exit 0
    fi
    sleep 2
done
exit 1
