# Shell-agent benchmark: Hemo 718f57a vs Tauri, Electron, Flutter (Linux)

> **Not like-for-like.** Hemo's larger example also implemented deletion,
> appearance settings, draft recovery, migration and per-note storage. The
> smaller rivals did not have that workload. Neither costs nor completion
> rates isolate framework effects. Original observations retained below;
> screenshot evidence at an OCR failure cannot establish an overall pass.

60 attempts: 5 frozen tasks × 3 runs × 4 frameworks. Raw rows: [raw/workflow-718f57a.jsonl](raw/workflow-718f57a.jsonl).

## Read this first

* **Frozen check verdicts: Hemo 15/15, Flutter 15/15, Tauri 9/15, Electron 9/15.** Do not quote these pass rates as a framework difference.
* **All 12 Tauri and Electron failures are gaps in the grader, not app failures.** Every priority and layout attempt on the two web fixtures failed. The OCR in `verify.py` cannot read text on the highlighted row of the shared web stylesheet. The frozen protocol says to treat OCR ambiguity as a gap, neither a success nor an edit failure. On that reading: Hemo 15/15, Flutter 15/15, Tauri 9/9, Electron 9/9, with priority and layout **not comparable** for the web fixtures.
* **Hemo used the most tokens and metered cost in every task**, and the most time in four of five.

## Method

* Hemo under test: main `718f57a`, for all 15 Hemo attempts and as the SDK and fixture snapshot for every framework. Pilot runs (older code) are not included.
* Tasks, checks, prepare and display scripts: byte-identical to `099a483`. No framework app, doc or prompt was tuned. The only change carried over is the one-file `bench/agent.py` file-list fix from `zero-one-release` (commit 7998534). It serves the legacy no-tools benchmark and is not used by this set.
* Measured agents: openai/gpt-6.3-astra, medium, one fresh agent per attempt, limits 720 s, 40 turns, 1.2M tokens. No attempt exceeded them.
* Runner (orchestration only): Gemini Helium high launched attempts 0–57. Its quota ran out, and Claude Sonnet 5.6 medium graded 56–57, launched and graded 58–59, ran the diagnostics and wrote this report.
* Two attempts at a time, never the same framework twice in a pair, framework order rotated per task. Both concurrent agents share one machine, so times include contention.
* Before the set, the selection check passed all four unmodified fixtures and failed all four seeded ones. **The other four checks had no such control**, which is how the OCR gap went unnoticed.
* No reruns. No attempt was discarded and no machine fault was recorded. Elapsed time is submission to first final report. Token and cost figures are read at grading time and can include a short follow-up turn some agents sent when their window closed.
* Metered cost of the 60 attempts: $21.35. Capy credits charged for them: $0 (connected plan). Excludes runner, grading and CI.

## Grader gap evidence

After the set, the 12 failed candidates were rebuilt and driven through the same interactions with a separate script ([diag.py](raw/workflow-diag/diag.py)). The frozen files and recorded verdicts were not changed.

* Priority ([failing state](raw/workflow-diag/prio.png), [both states](raw/workflow-diag/prio2.png)): the highlighted row and heading read "Urgent !Cedar", then "Cedar". OCR drops or garbles "Cedar" while the row is highlighted and reads it once another row is selected.
* Layout ([after Back](raw/workflow-diag/layout.png), [later states](raw/workflow-diag/rest.png)): Back shows the list alone with the highlighted "Pine" row; narrow detail and the two-pane 720 px state are correct.

This is visual inspection of screenshots, not an automated pass. The check's assertions after the failing one (including the clipboard read in priority) did not run for those 12.

## Where Hemo loses

* Metered cost: highest median in all five tasks, $6.89 total vs Flutter $5.04, Tauri $4.95, Electron $4.47.
* Tokens: highest median in all five tasks. 423k overall vs Tauri 276k, Flutter 259k, Electron 242k.
* Time: 109 s overall vs Electron 65, Tauri 83, Flutter 88. Slowest median in priority, layout, migration and shortcut; Tauri was slower in selection (125 vs 122 s).
* Turns: 17 overall vs 13–14.
* Largest gaps: migration (620k tokens vs Electron 320k) and layout (429k vs 225k).

The pass rate does not offset this: Flutter passed everything Hemo passed with lower median tokens, time and cost. This set does not explain why Hemo costs more; the transcripts have not been analysed for causes.

## Limits

One Notes fixture, Linux Xvfb with software graphics, three runs per cell. Development builds differ by framework. Not significance tests, and not evidence about general productivity or physical devices.

## Tables

Medians with ranges; "passes" is the frozen verdict.

### All 60 attempts

| Median (range) | Hemo | Tauri | Electron | Flutter |
|---|---|---|---|---|
| Frozen check passes | 15/15 | 9/15 | 9/15 | 15/15 |
| Grader OCR gaps | 0 | 6 | 6 | 0 |
| Total tokens, thousands | 423 (249–822) | 276 (180–444) | 242 (153–427) | 259 (190–538) |
| Model turns | 17 (11–25) | 14 (10–21) | 13 (9–20) | 14 (11–24) |
| Seconds | 109 (80–212) | 83 (53–138) | 65 (46–128) | 88 (64–146) |
| Metered USD | 0.41 (0.31–0.82) | 0.34 (0.21–0.46) | 0.29 (0.22–0.51) | 0.34 (0.20–0.50) |
| Metered USD, total | 6.89 | 4.95 | 4.47 | 5.04 |

### Selection

| Median (range) | Hemo | Tauri | Electron | Flutter |
|---|---|---|---|---|
| Frozen check passes | 3/3 | 3/3 | 3/3 | 3/3 |
| Grader OCR gaps | 0 | 0 | 0 | 0 |
| Total tokens, thousands | 442 (423–572) | 367 (243–444) | 342 (272–365) | 435 (399–502) |
| Model turns | 17 (17–21) | 17 (13–21) | 17 (14–18) | 21 (19–23) |
| Seconds | 122 (107–145) | 125 (85–138) | 88 (76–97) | 113 (108–119) |
| Metered USD | 0.48 (0.46–0.48) | 0.40 (0.24–0.46) | 0.30 (0.26–0.41) | 0.41 (0.34–0.47) |
| Metered USD, total | 1.42 | 1.10 | 0.97 | 1.22 |

### Priority

| Median (range) | Hemo | Tauri | Electron | Flutter |
|---|---|---|---|---|
| Frozen check passes | 3/3 | 0/3 | 0/3 | 3/3 |
| Grader OCR gaps | 0 | 3 | 3 | 0 |
| Total tokens, thousands | 324 (300–329) | 197 (180–228) | 172 (153–208) | 223 (190–244) |
| Model turns | 13 (12–13) | 11 (10–12) | 10 (9–11) | 13 (11–13) |
| Seconds | 94 (85–95) | 56 (53–88) | 53 (50–58) | 71 (64–71) |
| Metered USD | 0.32 (0.31–0.39) | 0.27 (0.21–0.28) | 0.26 (0.25–0.30) | 0.22 (0.20–0.32) |
| Metered USD, total | 1.02 | 0.76 | 0.81 | 0.74 |

### Layout

| Median (range) | Hemo | Tauri | Electron | Flutter |
|---|---|---|---|---|
| Frozen check passes | 3/3 | 0/3 | 0/3 | 3/3 |
| Grader OCR gaps | 0 | 3 | 3 | 0 |
| Total tokens, thousands | 429 (404–677) | 254 (215–287) | 225 (153–227) | 259 (217–365) |
| Model turns | 18 (18–25) | 14 (11–14) | 12 (9–13) | 14 (12–18) |
| Seconds | 115 (109–193) | 63 (62–69) | 54 (46–65) | 81 (73–99) |
| Metered USD | 0.39 (0.37–0.58) | 0.32 (0.28–0.32) | 0.29 (0.25–0.31) | 0.34 (0.21–0.41) |
| Metered USD, total | 1.34 | 0.92 | 0.85 | 0.96 |

### Migration

| Median (range) | Hemo | Tauri | Electron | Flutter |
|---|---|---|---|---|
| Frozen check passes | 3/3 | 3/3 | 3/3 | 3/3 |
| Grader OCR gaps | 0 | 0 | 0 | 0 |
| Total tokens, thousands | 620 (539–822) | 385 (316–418) | 320 (314–427) | 535 (436–538) |
| Model turns | 22 (21–22) | 18 (17–20) | 17 (17–20) | 24 (22–24) |
| Seconds | 177 (164–212) | 116 (104–120) | 117 (92–128) | 133 (130–146) |
| Metered USD | 0.63 (0.50–0.82) | 0.37 (0.35–0.40) | 0.30 (0.29–0.51) | 0.45 (0.42–0.50) |
| Metered USD, total | 1.95 | 1.12 | 1.10 | 1.37 |

### Shortcut

| Median (range) | Hemo | Tauri | Electron | Flutter |
|---|---|---|---|---|
| Frozen check passes | 3/3 | 3/3 | 3/3 | 3/3 |
| Grader OCR gaps | 0 | 0 | 0 | 0 |
| Total tokens, thousands | 325 (249–365) | 276 (272–279) | 242 (223–249) | 214 (212–245) |
| Model turns | 15 (11–16) | 14 (14–15) | 13 (12–13) | 12 (12–13) |
| Seconds | 87 (80–94) | 77 (75–83) | 64 (61–86) | 75 (71–88) |
| Metered USD | 0.39 (0.36–0.41) | 0.35 (0.34–0.36) | 0.24 (0.22–0.28) | 0.24 (0.21–0.30) |
| Metered USD, total | 1.16 | 1.05 | 0.74 | 0.75 |
