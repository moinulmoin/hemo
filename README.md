# ONeg

**Tiny native apps. Every OS. One codebase.**

Write your app once in [Blood](https://github.com/anomalyco/blood). ONeg builds it for Mac, Windows, Linux, iPhone and Android, with no browser inside.

[Website](https://moinulmoin.github.io/oneg/) · [Latest release](https://github.com/moinulmoin/oneg/releases)

![The same Messages app on Mac, Windows, Linux, iPhone and Android](docs/images/oneg.png)

## How small?

The same app, built with each framework. App size in MB:

| | ONeg | Tauri | Flutter | Electron | React Native |
|---|---:|---:|---:|---:|---:|
| Mac | **0.66** | 1.19 | 7.89 | 118 | |
| Windows | **0.74** | 1.13 | 11.5 | 159 | |
| Linux | **0.90** | 0.99 | 7.04 | 93 | |
| iPhone | **0.53** | 1.49 | 6.18 | | 6.70 |
| Android | **1.07** | 5.44 | 15.9 | | 21.9 |

It stays light while it runs. On an M4 Pro MacBook Pro, Messages uses 46 MB of memory just after opening. Flutter uses 69 MB, Tauri 77 MB and Electron 149 MB.

ONeg doesn't win everything. In our Windows laptop test, Flutter used less memory. In our Windows VM test, Electron built faster from scratch.

<sub>Mac and Linux: the Messages example. Windows, iPhone and Android: the Notes example. Versions 0.1 preview to 0.1.5. Compressed release builds, before Apple signing on iPhone, so store downloads will differ. Tauri uses the web engine already on the system. Mac memory: median of 8 runs on a non-Retina virtual display.</sub>

## What an app looks like

The heart of the counter you get from `oneg new`:

```blood
struct State { version: u64 = 1, count: u64 = 0 }
enum Msg { Increment, Host(Event) }

fn draw(s: State, env: Env, mut v: ui.View<Msg>) {
    let p = paper(env.dark)
    let page = v.style(ui.Style { bg: .Some(p.page), color: .Some(p.ink) })
    v.col("root", ui.Box { h: .Fill, align: .Center, justify: .Center, gap: 16.0, pad: ui.Insets.all(24.0), style: page }) { mut v =>
        let label = type_style(mut v, p.ink, 36.0, ui.FACE_BOLD)
        v.text("value", "Count: ${s.count}", label)
        kit_button(mut v, "increment", "Increment", .Increment, p, .Primary)
    }
}

fn on(mut s: State, msg: Msg, mut _cmds: ui.Cmds<Msg>, mut _out: Vec<Request>) {
    if msg is .Increment { s.count += 1 }
}
```

For something bigger, see [Messages](examples/messages/app.blood) or [Notes](examples/notes/app.blood).

## Try it on a Mac

You need an Apple Silicon Mac with Xcode and Python 3.10 or newer.

```sh
git clone https://github.com/moinulmoin/oneg.git
cd oneg
bash install
export PATH="$HOME/.local/bin:$PATH"
oneg new ../counter
cd ../counter
oneg dev --target macos
```

Change a label in `app.blood` while the app is open and it updates in place. This live reload works on Mac and Linux.

To build the release app, run `oneg build --target macos`.

**Other platforms:** [Linux](docs/setup.md#start-on-linux-x86-64) · [Windows](docs/setup.md#start-on-windows-x64) · [iPhone simulator](docs/setup.md#start-on-an-apple-silicon-mac) · [Android](docs/setup.md#android-from-mac-or-linux)

## Works with coding agents

Every new app comes with an `AGENTS.md` and a Blood skill. An agent can search the docs offline, then see, tap and type in the running app:

```sh
oneg docs "keyboard shortcut"
oneg build --target headless --dev
oneg ui see --on headless --json
```

There is also an MCP server: `oneg mcp --on headless`.

## Early preview

This is 0.1.5. Before you build on it, know that:

- Phones are tested only in the iOS Simulator and an Android emulator.
- Right-to-left text doesn't work yet.
- Emoji on Linux are grey.
- The Windows installer is unsigned.
- To put an app on an iPhone, you need your own Apple developer account.

See the [0.1.5 release notes](docs/release-0.1.5.md) for what changed.

## Learn more

- [Setup, commands and limits for each platform](docs/setup.md)
- [How ONeg works](ARCHITECTURE.md)
- [Benchmarks and how we measured them](bench/results.md)

## License

[MIT](LICENSE). Blood and other third-party work: [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
