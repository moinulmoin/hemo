# Notes v2: five changes to a running Linux app

**Hemo passed all three attempts on four tasks, but only two on layout.**
The other three apps passed all three attempts on each task after one
grader replay. Hemo had the longest median time on every task. On filtered
selection it used fewer median tokens, turns and model dollars than Tauri
and Flutter, but more than Electron. On the other four tasks Hemo had the
highest medians on all three measures.

We make Hemo. This is one small app, one model and three samples per cell.
It does not establish a general ranking. Do not pool with the earlier
unequal-scope workflow or the no-tools edit test.

## Measurements

Median [minimum–maximum], including failures. Tokens include repeated cached
context. Seconds run from prompt submission to first final response or
forced stop, including scheduling, not prebuild or grading. USD is metered
model usage, not a bill. [Raw rows](attempts.jsonl) · [Tasks](tasks.json) ·
[Rules](RULES.md) · [Control observations](controls.jsonl)

| Task | App | Verified | Tokens | Turns | Seconds | USD |
|---|---|---:|---:|---:|---:|---:|
| selection | hemo | 3/3 | 316,154 [311,251–355,700] | 17 [17–19] | 157.8 [136.2–176.3] | 0.26 [0.24–0.27] |
| selection | tauri | 3/3 | 347,501 [294,008–386,881] | 19 [16–21] | 111.3 [103.6–121.4] | 0.27 [0.24–0.29] |
| selection | electron | 3/3 | 261,196 [241,069–276,981] | 15 [14–16] | 89.8 [75.4–90.0] | 0.21 [0.19–0.21] |
| selection | flutter | 3/3 | 368,773 [365,382–384,708] | 20 [20–21] | 124.3 [122.7–130.7] | 0.28 [0.27–0.28] |
| priority | hemo | 3/3 | 252,358 [229,221–293,508] | 14 [13–16] | 102.5 [97.6–114.8] | 0.20 [0.18–0.22] |
| priority | tauri | 3/3 | 191,246 [188,595–212,266] | 11 [11–12] | 54.0 [52.9–65.0] | 0.16 [0.15–0.17] |
| priority | electron | 3/3 | 187,554 [186,552–188,188] | 11 [11–11] | 50.7 [50.0–55.4] | 0.15 [0.15–0.15] |
| priority | flutter | 3/3 | 223,529 [221,988–267,042] | 13 [13–15] | 79.6 [74.1–80.7] | 0.18 [0.17–0.22] |
| layout | hemo | 2/3 | 902,976 [732,620–1,101,662] | 31 [24–40] | 208.8 [148.6–314.2] | 0.72 [0.61–0.79] |
| layout | tauri | 3/3 | 194,527 [172,223–212,861] | 11 [10–12] | 51.8 [51.6–59.2] | 0.16 [0.15–0.18] |
| layout | electron | 3/3 | 188,886 [188,173–245,495] | 11 [11–14] | 56.6 [51.0–59.6] | 0.16 [0.15–0.19] |
| layout | flutter | 3/3 | 207,433 [206,623–224,642] | 12 [12–13] | 67.2 [60.2–81.3] | 0.17 [0.17–0.19] |
| migration | hemo | 3/3 | 385,530 [364,251–503,881] | 19 [18–23] | 184.2 [150.5–241.8] | 0.34 [0.30–0.43] |
| migration | tauri | 3/3 | 278,376 [274,843–321,364] | 15 [15–17] | 86.8 [69.6–94.0] | 0.25 [0.23–0.28] |
| migration | electron | 3/3 | 276,252 [252,503–334,723] | 15 [14–18] | 85.1 [84.4–96.2] | 0.25 [0.23–0.28] |
| migration | flutter | 3/3 | 280,081 [274,085–334,515] | 15 [15–17] | 96.3 [94.7–139.5] | 0.25 [0.24–0.31] |
| shortcut | hemo | 3/3 | 637,291 [499,338–828,836] | 24 [20–30] | 148.2 [144.7–202.5] | 0.50 [0.43–0.65] |
| shortcut | tauri | 3/3 | 203,847 [174,299–246,429] | 12 [10–14] | 74.6 [71.1–100.0] | 0.18 [0.17–0.21] |
| shortcut | electron | 3/3 | 244,739 [225,386–358,207] | 14 [13–20] | 85.4 [75.6–86.5] | 0.20 [0.19–0.27] |
| shortcut | flutter | 3/3 | 277,337 [234,287–292,387] | 15 [13–16] | 95.1 [82.5–113.1] | 0.22 [0.20–0.24] |

## Where Hemo took work

* **Layout:** both successful edits used `v.width() >= 720.0`. Agents searched
  SDK sources and signatures to find the actual viewport width rather than
  the existing coarse size class. One tried multiple field names and ran
  out of turns with `v.available_width` still in the source. The two web apps
  needed CSS edits; Flutter already had an explicit threshold and row height.
* **Shortcut:** all three Hemo edits ultimately bound `v.key` with `cmd`
  and `shift` to the existing Save action. Discovering that binding involved
  searching host input handling and UI sources or signatures. A Linux
  Ctrl+Shift+S example and a documented width/row-height example are concrete
  opportunities. These observations do not isolate the effect of docs.

## Method and limits

Fresh Medium Linux machines (2 CPUs, 8 GiB), adjacent pairs with rotating
framework order, GPT-6.3 Astra medium non-fast on subscription. A worker
could inspect its own staged tree, edit, build and drive the app. Hemo's
shipped guidance and UI driver were available; the others were not given
Flutter's `dart mcp-server` or third-party drivers such as Playwright.
Availability did not guarantee a built development binary. Authored source
tokens (o200k_base), app only / including used local kit: Hemo 1,531 / 2,794;
Tauri 1,663 / 1,663; Electron 1,531 / 1,531; Flutter 1,201 / 1,201.
[Scope and staging](README.md) · [File counts](sizes.jsonl)

Frozen tasks, app fixture and verifier at `fb582e9`, deployment at `4e7cd92`,
Hemo at `c791316`. Limits: 720 seconds, 40 turns, 1,200,000 tokens, whichever
came first. Submission and response timestamps use platform clocks, not
a continuous local monotonic trace. The runner sampled roughly every four
seconds; collection, transfers and scheduling could delay a poll. Final
usage was checked against the caps. The forced stop uses detection time.
Grading started in trial order, with some builds overlapping the next pair.
Each candidate was rebuilt from exported source on a fresh staged copy,
then tested in a real window on a separate display with disposable profiles.
Worker claims did not decide grades.

### Blind review

* Trial 10 (e5cd4), Hemo layout: forced stop at 40 turns without a final.
  Independent build rejected an unknown field. No window, no replay; fail.
* Trial 25 (8f6e0), Flutter priority: task passed, then X11 `BadWindow`
  during window discovery before the smoke interactions. No first-failure
  image. A reviewer given redacted diagnostics ordered one full clean-display
  replay. The temporary binary had been cleaned up, so we rebuilt the same
  archived source from the same staging archive rather than retaining the
  original binary. All assertions passed. The reviewer checked cropped
  states and clipboard values through deselection, reversal, search, save,
  discard, relaunch and compact navigation and accepted the pass. Styling
  can reveal a framework. Both observations are retained. Without this
  replay Flutter priority has two verified passes and one grading gap.
* No migration check failed on any framework. No other replay, replacement
  or machine fault.

### Audit and costs

Observed contamination: Hemo 0/15, Tauri 0/15, Electron 0/15, Flutter 0/15.
Shared mounts existed. We checked platform tool transcripts against private
command records before grading; this is an access audit, not proof of
physical isolation. All 848 command inputs were recorded, but only 827
wrapper results: 19 trials have incomplete return telemetry, mostly launches
still open at export and one interrupted edit loop. The strict event-pair
check in `audit.py` rejects these incomplete logs; their inputs were
resolvable from both records. Returned-byte totals are partial there.
Raw IDs are zero-based submission order; hashes identify private candidate
archives. Reasoning tokens are part of output. The replay is a separate
row, not a fourth attempt.

Measured task model usage **$15.60**; registration **$6.74** separately.
Summed worker meters including registration: $22.34 model and $1.05 VM.
Blind reviewer: $0.16 model and $0.01 VM. Meters are platform snapshots
rounded to cents; model deltas subtract the pre-task snapshot. They exclude
the coordinating thread. **Incremental charged total including coordination:
$0.00** (thread charge stayed at $0.62). No paid model fallback.
