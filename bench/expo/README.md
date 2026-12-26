# Expo Notes

From this directory, use Node 24 and `npm ci`. The lockfile pins Expo SDK 58
and React Native. Run `npm run check` for TypeScript, and
`npx expo export --platform android --platform ios` to check production JS
bundling. The export alone is not an installable app.

Build and run **Release**, not Expo Go or a development server:

- Android: set up Android Studio, SDK and JDK for React Native, connect the
  target, and run `npm run android -- --device`. The generated Gradle project
  puts the release APK under `android/app/build/outputs/apk/release/`.
  To build without installing, `npx expo prebuild --platform android --no-install`
  then `cd android && ./gradlew :app:assembleRelease -PreactNativeArchitectures=arm64-v8a`.
  Use `x86_64` instead on an x86 emulator for UI checks only; an ARM-only APK
  can install there and still fail at launch in React Native's library loader.
- iOS: on macOS with Xcode and CocoaPods, run `npm run ios -- --device`.
  Select a simulator or a provisioned iPhone; physical devices need a signing
  team. Both commands generate the native project on first use.

App ID: `org.notesbench.expo`. Start with cleared app data for a fresh dataset.
The first note opens blank. Below 600 points, tap Notes to search; at 600
and above both panes are visible. Search `note 1000`, open it, enter two
lines and tap Save. Restart without clearing data and search for text on line
two; the result should show line one. Edits persist in app-private SQLite
only on Save.
