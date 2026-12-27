# Notes v2 preregistration — frozen for independent review

Use the reviewed deployment amendment with the behavior, ordered tasks,
fixture sources and verifier frozen at `fb582e9`. Pin Hemo
to main `c791316a56850bbd05e6fdeedd69cd1de52bd02f`. No protocol changes
after the first agent is assigned. A material defect stops the set; publish
incomplete rows and require a new reviewed version, not retroactive tuning.

## Execution

1. Require independent review, separate authorization, the complete control
   gate below, and a clean, disposable Linux worker **without the benchmark
   checkout, sibling trials, control projects, prior agent histories or
   project secrets**. Stage off-worker. Provision just one
   prebuilt trial tree at its original absolute path, with the same base
   toolchain image, warm caches and X stack. No shared writable SDK/cache.
   Stop the worker immediately after exporting candidate and private logs.
   A platform-provided shared folder may remain mounted; do not describe
   it in the prompt. Apply the audit below even when no mount was detected.
2. Serial, one agent and one grade at a time, Medium Linux (2 CPUs, 8 GiB)
   for all four, fresh worker with an explicit empty repository list. Three
   repetitions of the five tasks in JSON order. Block number `b = 5*r+t`
   (zero-based); rotate `[hemo, tauri, electron, flutter]` left by `b % 4`.
   `trial = 4*b + position`. No pilot or task feedback. Prebuild once
   before submission. Fresh GPT-6.3 Astra, medium, non-fast, generated
   prompt only. No access to evaluator, other examples or Internet.
3. Record monotonic submission to first final response, including scheduling
   but not preparation or grading. Runner monitors live usage at least every
   five seconds and stops the worker at 720 s, 40 turns or 1,200,000 tokens
   including cached context, whichever first. At final snapshot enforce
   exact limits even for polling overshoot. Final at or below all limits
   qualifies; timeout, forced budget stop, overshoot, abandonment, invalid
   edit scope, candidate build failure, app crash or behavioral failure
   counts as failed. Keep work, actual consumed resources and reason. Never
   replace a failed model attempt. Stop before further submissions on quota
   exhaustion; no silent paid fallback.
4. Grade immediately in submission order. Archive immutable edited sources
   and shell events. Rebuild on the grader from a fresh copy of the matching
   staged tree plus edits (including any allowed private kit edits), never
   trust agent binaries or profiles. Use separate Xvfb, D-Bus and profile.
   Allow 180 s each for rebuild and verification. Run the task first, then
   the baseline smoke in a separate blank profile on every candidate still
   eligible for a pass. A prior decisive failure short-circuits. For layout
   substitute the new row size and breakpoint. Do not use the agent's words
   to infer app behavior. Record claimed running-app evidence separately.

## Decisions, not discretionary retries

* After **every** attempt, before inspecting outcomes, the evaluator runs
  `audit.py` on the private command ledger, checks the call IDs against
  telemetry, and manually inspects every command, including embedded
  scripts, expansions, redirections and links. Also review any available
  platform command records. Reading outside the staged tree (including
  shared folders) contaminates the attempt. Ordinary execution of system
  tools and implicit runtime loads of system libraries, fonts, process or
  display facilities are not project reads. No out-of-tree scratch or
  document reads. Treat missing, bypassed, altered or ambiguous records as
  contaminated, never as proof of isolation. The wrapper cannot detect
  unreported direct tools; disclose that limitation. Never publish private
  command text. Retain sanitized verdict and reason in the result.
* Same rule for all frameworks: exclude a contaminated attempt from task
  summaries, retain it in raw rows and spend, then rerun that slot once
  on a new worker, without feedback. If contamination recurs, leave a gap
  and stop for review. At most one replacement per slot across all causes.
  No rerun if it would exceed the spending limit.
* Use a single worker size throughout. Track the full set's incremental
  charged credits including runner and replacements. Before every launch
  reserve remaining awake time through timeout, staging, export and billed
  wind-down at the posted rate without assuming included minutes. Monitor
  during work; stop and report before total charges would reach $5. No
  fallback to a paid model route. Dry runs are separate.

* Retain logs, first failing step and window image (`EVIDENCE`) for each
  failure. Independent reviewer sees a randomized ID, task, interaction
  sequence, redacted diagnostics and cropped states, not framework/model
  labels, costs, source, agent narrative or totals. Native styling may
  still reveal a framework. Review **every failure** before unblinding.
* A reviewer may order **one** independent replay of the identical built
  candidate on a clean display for suspected input loss, clipboard/OCR or
  geometry ambiguity, or a host/display fault. Reproduce the whole task
  and smoke, including assertions after the failure. Use visual inspection
  of the real window and exact clipboard values; target the corresponding
  controls rather than literal pixels. A legible badge or equivalent text
  in the required location counts regardless of appearance. Only overturn
  on direct evidence of grader error and all behaviors observed correct.
  Record both outcomes and rationale. Unresolved ambiguity is a grading
  gap, not a pass; no extra model call. Never reinterpret a lone screenshot
  as evidence of later states.
* Rubric: selection opens the actual filtered identities even for duplicate
  titles, edits and restores the right rows. Urgent appears before the title
  in both places, survives deselection, never tags a plain neighbor, reverses
  live, and does not rewrite text. Layout keeps search/toolbar heights, 64 px
  rows in both modes, narrow detail/Notes/list/reselection at 390 and 719,
  two panes at 720. Migration reads both old bodies unmarked, marks only the
  saved one, then both independently across relaunches, not the third.
  Shortcut discards unsaved Oak, restores Maple only after Ctrl+Shift+S,
  preserves button save. Require baseline search, switch, explicit save,
  unsaved loss, relaunch and compact navigation. See SPEC.md.
* Only documented host loss, service outage, broken pristine environment or
  missing platform accounting qualifies as machine fault, decided by the
  independent reviewer against platform logs and pristine controls. Slow
  build, ordinary model/tool errors and timeouts alone do not. Preserve the
  fault row; at most one replacement in that slot before moving on. A second
  machine fault stops the set. Grader-only faults never replace an agent.

## Reporting

Publish every original, replay and fault row separately. For each app/task
show k/3 verified, gaps explicit, and median [min–max] for total tokens,
turns, elapsed seconds and metered USD including **all** non-machine-fault
attempts (failures, timeouts and gaps included). Show actual n if interrupted;
no imputation. Report charged USD separately; include replacement costs
and machine faults in spend, not double-counted in task summaries. Retain
token breakdown, IDs, timestamps, order, SHA, usage limits, verdict/reason,
evidence and completeness of wrapper logs. No build-wait statistic, pooled
winner, percentages, significance claims or general productivity ranking.
We make Hemo. This is one small Linux app, one model and three samples per cell.
