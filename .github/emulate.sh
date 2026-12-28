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
for name in app.notes org.notesbench.notes org.notesbench.expo org.notesbench.tauri; do
    component=$(adb shell cmd package resolve-activity --brief "$name" | tr -d '\r' | tail -1)
    adb shell am start -W -n "$component"
    sleep 6
    adb exec-out screencap -p > "output/$name.png"
    adb shell pidof "$name" || true
    adb shell dumpsys meminfo "$name" > "output/$name.txt"
    adb shell am force-stop "$name"
done
adb logcat -b crash -d | grep -E 'FATAL|Exception|UnsatisfiedLink|signal |Error' | cut -c1-180 | head -40 || true
