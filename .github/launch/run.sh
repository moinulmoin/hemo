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
J="$ANDROID_HOME/platforms/android-35/android.jar"
export DIAG="$PWD/.github/launch"
export OUT="$PWD/apks"
python3 "$DIAG/trace.py"
for run in editor demand base; do
    export RUN="$run"
    tools/build android release examples/notes
    grep -q OTrace .oneg/android/release/notes/android/host/vulkan_android.c
    cp .oneg/android/release/notes/view.apk "apks/$run.apk"
done
renderer="$PWD/.oneg/android/release/pkg/ui/android/host"
mkdir "$RUNNER_TEMP/minimal"
cp hosts/android/{AndroidManifest.xml,manifest.py} "$RUNNER_TEMP/minimal"
(
    cd "$RUNNER_TEMP/minimal"
    mkdir classes
    javac -source 17 -target 17 -cp "$J" -d classes "$DIAG/Main.java"
    d8 --lib "$J" --min-api 28 --output . $(find classes -name '*.class')
    for target in aarch64 x86_64 renderaarch64 renderx86_64; do
        arch=${target#render}
        abi=$arch
        if [[ $arch == aarch64 ]]; then abi=arm64-v8a; fi
        mkdir -p lib/"$abi"
        sources=("$DIAG/clear.c" -lvulkan)
        if [[ $target != "$arch" ]]; then
            sources=("$DIAG/render.c" -I"$renderer" "$renderer"/{vulkan_android,vulkan_text_android,text_android,text_atlas_android}.c -lm -ldl)
        fi
        "$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/$arch-linux-android28-clang" -std=c23 -Oz -shared -fPIC -s -Wl,-z,max-page-size=16384 -Wl,--no-undefined "${sources[@]}" -landroid -llog -o lib/"$abi"/libnotes.so
        APP_MODE=release APP_ID="org.launch.$target" python3 manifest.py
        aapt2 link -o u.apk --manifest AndroidManifest.xml -I "$J"
        zip -q u.apk classes.dex
        zip -q -0 u.apk lib/"$abi"/libnotes.so
        zipalign -P 16 -f 4 u.apk a.apk
        apksigner sign --ks "$ANDROID_KEYSTORE" --ks-key-alias sample --ks-pass env:ANDROID_STORE_PASSWORD --out "$OUT/$target.apk" a.apk
        apksigner verify "$OUT/$target.apk"
        zipalign -c -P 16 4 "$OUT/$target.apk"
    done
)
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
        python3 -u "$DIAG/sample.py"
        exit 0
    fi
    sleep 2
done
exit 1
