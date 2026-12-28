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
for _ in {1..180}; do
    kill -0 "$pid"
    [[ $(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true) == 1 ]] && break
    sleep 2
done
adb root
adb wait-for-device
adb shell getprop ro.product.cpu.abilist
adb shell wm size 720x1440
adb shell wm density 280
for scale in window_animation_scale transition_animation_scale animator_duration_scale; do
    adb shell settings put global "$scale" 0
done
adb shell wm dismiss-keyguard
for apk in inputs/*.apk; do
    adb install --no-streaming "$apk"
done
adb shell am start -W -n org.notesbench.expo/.MainActivity >/dev/null
sleep 5
adb logcat -b crash -d > output/crash.txt
adb shell am force-stop org.notesbench.expo
cat >apps.json <<'JSON'
{"oneg":["app.notes",86,106],"flutter":["org.notesbench.notes",78,105],"tauri":["org.notesbench.tauri",84,66]}
JSON
python3 -m pip install pillow
PROBE=1 python3 .github/launch.py
