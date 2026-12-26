set -euo pipefail
cd "$(dirname "$0")"
U=${1:?pass path to v0.0.24/pkg/ui}
rm -rf classes stage
mkdir -p android mac stage/lib/arm64-v8a classes
cp -r "$U"/android/{host,AndroidApp.h} android/
cp "$U"/{ui_host_abi.h,ui_host_abi_gen.h,ui_clips.h,ui_icons.h} .
cp "$U"/mac/ui_types.h mac/
export PATH=~/.blood/bin:$PATH ANDROID_NDK_HOME=~/android-sdk/ndk/29.0.14206865
S=~/android-sdk; B=$S/build-tools/35.0.0; J=$S/platforms/android-35/android.jar
blood pkg lock
javac -source 17 -target 17 -cp "$J" -d classes Main.java "$U"/android/java/org/bloodlang/ui/*.java
$B/d8 --lib "$J" --min-api 28 --output stage $(find classes -name '*.class')
if ! test -e ../debug.jks; then keytool -genkeypair -keystore ../debug.jks -storepass android -keypass android -alias debug -keyalg RSA -validity 365 -dname CN=Debug; fi
blood build notes.main --emit cdylib --target android-arm64 -o libnotes.so
cp libnotes.so stage/lib/arm64-v8a/; rm -f u.apk
$B/aapt2 link -o u.apk --manifest AndroidManifest.xml -I $J
(cd stage && zip -q ../u.apk classes.dex && zip -q -0 ../u.apk lib/arm64-v8a/libnotes.so)
$B/zipalign -P 16 -f 4 u.apk a.apk && $B/apksigner sign --ks ../debug.jks --ks-pass pass:android --out view.apk a.apk; ls -l *.so *.apk
