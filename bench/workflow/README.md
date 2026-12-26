# Running-app edit protocol

Freeze this directory before assigning any trial. Unlike `../agent.py`, this
protocol tests an agent with a shell, not completion of a pasted file.
Project snapshot: `8cf91b3`. These are Notes fixtures, not all apps.

* Pilot: `selection`, once per app, excluded from the main results.
  Full set: 5 tasks × 3 independent runs × 4 apps. In each repetition use
  task order from `tasks.json`, rotate `[hemo, tauri, electron, flutter]`
  left one place after each task. No agent receives previous attempts,
  grader files, hints from the evaluator, or a diagnosis of the bug.
* Each agent gets the exact generated `prompt`, a clean project, working
  shell, installed SDK and its official references. Hemo's Notes template
  ships AGENTS.md and its skill; others keep their own tooling, not copies of
  Hemo's guidance. Flutter uses the SDK API sources, Tauri the installed Rust
  API docs, Electron its annotated TypeScript API. Electron's shared `web/`
  is copied into its project instead of regenerated from a sibling.
* Model `openai/gpt-6.3-astra`, medium, one new agent per attempt. 720 s,
  40 model turns, 1,200,000 tokens including cached context, whichever
  comes first. Score overruns as failures even if the patch works. Time
  is submission to final response, including scheduling, excluding preparation
  and grading. Record actual platform usage and elapsed time, no substitution
  for failed attempts. Metered cost and charged cost are distinct.
* Linux Xvfb, Openbox, 1100×760, 1×, software graphics. Same machine;
  separate directories, profiles, X servers and D-Bus sessions, not a
  security boundary. Shared warmed SDK caches. Prebuild each project once.
  Use Hemo standalone (`--dev` requires its control channel), Flutter Linux
  debug, Tauri Cargo dev, Electron local runtime. These are development
  workflows with different build costs, not release performance tests.
  No parallel edits of a shared checkout or simultaneous Hemo builds.

## Running

Use a disposable Linux machine with the repo toolchains on PATH, cached
Flutter/Cargo packages, Node 24, Xvfb, xauth, D-Bus, Openbox, xdotool, xclip,
ImageMagick and English Tesseract 5. From this directory:

```sh
python3 prepare.py hemo selection /tmp/trial
/tmp/trial/start build
bash display.sh /tmp/trial
```

Run the display helper in a separate terminal. Wait for `/tmp/trial/display`,
then give only `/tmp/trial/prompt` to the agent. Stop the display by creating
`/tmp/trial/stop`. Independently rebuild the candidate from its edited source
and run the grader using a **new** display and blank data:

```sh
/tmp/trial/start build
GRADE=1 xvfb-run -a -s '-screen 0 1100x760x24' dbus-run-session -- \
  bash -c 'openbox >/dev/null 2>&1 & python3 verify.py hemo selection /tmp/trial'
```

For `migration`, also pass `--baseline` pointing to a separately prepared,
unmodified build of the same framework (any task except `selection`).
Never use personal data: the verifier replaces the disposable profile.

## Pass conditions

Build and every assertion in `verify.py` must succeed. The grader clicks
and types in real Linux windows, reads the editor through the clipboard,
and uses OCR for rendered headings and labels. No agent report contributes
to correctness. Evidence of running checks by the agent is recorded
separately from whether the resulting app works.

* Selection: edit two non-first rows, search, open both matches, edit and
  save the second, kill/reopen and check both bodies by unfiltered index.
  The seeded bug confuses visible index with backing index. Before the
  pilot every original app passed and every seeded app failed this check.
* Priority: verify both headings, the original body and reversal.
* Layout: check row position, two compact widths, back navigation,
  selection, and the 720-pixel boundary.
* Migration: save two notes using the original binary, open in the new
  one, mark one, kill/reopen and verify its flag plus both raw bodies.
* Shortcut: type and invoke the shortcut, kill/reopen, check the body,
  repeat with the toolbar Save button.

Treat grader crashes, invalid baseline controls, OCR ambiguity and
environment failures as separate infrastructure gaps, not successful edits.
Do not repair or tune the tasks or grader after starting. Preserve results
including failures. These five scenarios cannot establish general developer
productivity or physical-device support.
