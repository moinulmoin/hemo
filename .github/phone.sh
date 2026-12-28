set -euo pipefail
out=$PWD/output
mkdir "$out"
if [[ $RUNNER_OS == Linux ]]; then
    os=android
    ls "$ANDROID_HOME"/{ndk,platforms,build-tools}
    find "$ANDROID_HOME/system-images" -name system.img || true
    mkdir -p ~/.gradle
    echo android.builder.sdkDownload=false >> ~/.gradle/gradle.properties
    cat > ~/.gradle/init.gradle <<'EOF'
beforeProject { p ->
  ["com.android.application", "com.android.library"].each { id ->
    p.pluginManager.withPlugin(id) {
      p.androidComponents.finalizeDsl { dsl ->
        dsl.ndkVersion = "29.0.14206865"
        if (id == "com.android.application") {
          dsl.packaging.jniLibs.useLegacyPackaging = false
        }
      }
    }
  }
}
EOF
    export ANDROID_KEY_ALIAS=notes ANDROID_KEYSTORE=$RUNNER_TEMP/key ANDROID_STORE_PASSWORD=$(openssl rand -hex 20)
    keytool -genkeypair -alias notes -keystore "$ANDROID_KEYSTORE" -storepass:env ANDROID_STORE_PASSWORD -keyalg RSA -dname CN=Notes
else
    os=ios
    xcodebuild -version
fi
case "$1" in
tauri)
    cd bench/tauri
    npm install --prefix "$RUNNER_TEMP/cli" @tauri-apps/cli@2.13.1
    cli="$RUNNER_TEMP/cli/node_modules/.bin/tauri"
    if [[ $os == android ]]; then
        export NDK_HOME=$ANDROID_HOME/ndk/29.0.14206865
        rustup target add aarch64-linux-android
        "$cli" android init --ci --skip-targets-install
        "$cli" android build --ci --apk --target aarch64
        apk=$(find gen/android -name '*.apk' | head -1)
    else
        rustup target add aarch64-apple-ios
        "$cli" ios init --ci --skip-targets-install
        "$cli" ios build --ci --no-sign --archive-only --target aarch64
        app=$(find gen/apple -path '*/Products/Applications/*.app' | head -1)
    fi
    ;;
oneg)
    bash install
    tools/build "$os" release > "$RUNNER_TEMP/build.log" || { tail -25 "$RUNNER_TEMP/build.log"; exit 1; }
    cd .oneg/"$os"/release/notes
    apk=view.apk
    app=Notes.xcarchive/Products/Applications/Notes.app
    ;;
flutter)
    python3 bench/flutter/prepare.py
    cd bench/flutter/generated
    if [[ $os == android ]]; then
        flutter build apk --release --target-platform android-arm64 --split-debug-info="$RUNNER_TEMP/debug"
        apk=build/app/outputs/flutter-apk/app-release.apk
    else
        flutter build ios --release --no-codesign --split-debug-info="$RUNNER_TEMP/debug"
        app=build/ios/iphoneos/Runner.app
    fi
    ;;
expo)
    cd bench/expo
    npm ci
    export NODE_ENV=production
    npx expo prebuild --platform "$os" --no-install
    cd "$os"
    if [[ $os == android ]]; then
        ./gradlew :app:assembleRelease -PreactNativeArchitectures=arm64-v8a -Pandroid.enableMinifyInReleaseBuilds=true -Pandroid.enableShrinkResourcesInReleaseBuilds=true --max-workers=3
        apk=app/build/outputs/apk/release/app-release.apk
    else
        pod install
        xcodebuild -quiet -workspace Notes.xcworkspace -scheme Notes -sdk iphoneos -configuration Release -derivedDataPath build CODE_SIGNING_ALLOWED=NO ARCHS=arm64 STRIP_INSTALLED_PRODUCT=YES DEPLOYMENT_POSTPROCESSING=YES build
        app=build/Build/Products/Release-iphoneos/Notes.app
    fi
    ;;
esac
if [[ $os == android ]]; then
    cp "$apk" "$out/app.apk"
else
    ditto -c -k --keepParent "$app" "$out/device.zip"
fi
