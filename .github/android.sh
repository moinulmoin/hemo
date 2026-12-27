#!/usr/bin/env bash
set -euo pipefail
export PATH="$ANDROID_HOME/cmdline-tools/latest/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/29.0.14206865"
export ANDROID_USER_HOME="$RUNNER_TEMP/android-user"
export ANDROID_AVD_HOME="$ANDROID_USER_HOME/avd"
mkdir -p "$ANDROID_AVD_HOME"
image='system-images;android-35;google_apis;x86_64'
sdkmanager 'platforms;android-35' 'build-tools;35.0.0' 'ndk;29.0.14206865' 'emulator' "$image" </dev/null
avdmanager create avd -n notes -k "$image" --device pixel_6 <<< no
emulator -list-avds | grep -Fx notes
sudo chown "$(id -u)" /dev/kvm
emulator -avd notes -no-window -no-audio -no-boot-anim -no-snapshot -accel on -gpu swiftshader -feature Vulkan &
pid=$!
trap 'kill "$pid" || true' EXIT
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
        hosts/android/check
        mkdir -p "$RUNNER_TEMP/field-shots"
        APP_DIR=examples/notes APP_NAMESPACE=notes APP_NAME=Notes python3 tests/field_verify.py --target android --app notes --shots "$RUNNER_TEMP/field-shots"
        python3 agent/ui.py ui examples/notes/library-compact.json --on android --json > "$RUNNER_TEMP/library-android.jsonl"
        tools/cli replay "$RUNNER_TEMP/notes.json" --on android --json
        hosts/android/check-watch
        exit 0
    fi
    sleep 2
done
echo 'Android emulator did not finish booting' >&2
exit 1
