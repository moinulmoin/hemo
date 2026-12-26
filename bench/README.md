# Notes comparison · private only

Use disposable profiles on dedicated machines. Each fixture opens the first of
1,000 blank notes, numbered Note 0001…1000. Filter on title or body, select a
row, edit the body (first line becomes the title), Save, force quit and reopen.
Below 600 logical pixels Notes returns to the list. Save writes the collection,
not each keystroke. Do not publish VM, simulator or software-rendered numbers.

## Release builds (run from `bench/`)

* Tauri 2.13.1: install the Tauri v2 desktop prerequisites and stable Rust.
  `cd tauri && cargo build --release --locked` → `target/release/notes`.
  Requires the OS webview (WebKitGTK 4.1, WKWebView or WebView2).
* Electron 45.8.2: Node 24, `cd electron && npm ci && npm run build` →
  `dist/Notes-<os>-<arch>/`. Includes Chromium. Both web apps package the
  same vanilla DOM UI with separate native persistence bridges.
* Flutter 3.50.4: `cd flutter && python3 prepare.py && cd generated` then
  `flutter build linux --release` (or windows, macos, apk, ios). Includes
  Flutter engine. The script creates standard hosts in `generated/`; change
  `lib/main.dart` outside that directory, then rerun the script.
