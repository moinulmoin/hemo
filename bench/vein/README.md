# Vein Notes

This is a Blood app for [atresnjo/vein](https://github.com/atresnjo/vein).
Install Blood 0.0.23. From this directory, stage the app as an upstream
workspace member in a fresh checkout:

```sh
work=$(mktemp -d)
git clone https://github.com/atresnjo/vein.git "$work/vein"
git -C "$work/vein" checkout --detach 6e87aa85b634c1ad746475a2f4f90271e049bbff
mkdir "$work/vein/apps/notes"
cp *.blood vein.conf "$work/vein/apps/notes/"
cd "$work/vein"
blood pkg fetch
blood check apps/notes
blood test apps/notes
```

The headless test runs on Linux. It uses Vein's Probe for compact navigation,
the 1,000 rows, case-insensitive title and body search, explicit Save and a
fresh wide instance loaded from the saved bytes. Probe substitutes a host;
this does not test the phone filesystem.

Use upstream's supported Apple silicon Mac toolchain for release builds.
From the Vein checkout above, without `--dev`:

- Android: follow `docs/android.md` and `tools/android/setup` (JDK, NDK,
  Android SDK 35 and build tools 35.0.0). `bin/vein build notes --android`
  produces `build/notes-android/Notes.apk`. `bin/vein run notes --android`
  installs and launches on a connected **arm64** target (API 28+).
- iOS: install Xcode. `bin/vein run notes --ios` targets the booted simulator.
  For a provisioned iPhone, put `TEAM=your_team_id` in `apps/notes/local.conf`
  and use `bin/vein run notes --device`. Requires iOS 17.4+.

App ID: `org.notesbench.vein`. Start with cleared app data for a fresh
dataset. On compact screens tap Notes to search; the sidebar stays visible
at widths of 600 and above. Save writes `notes.json` via Vein's private
file commands. Relaunch without clearing data to check persistence.
