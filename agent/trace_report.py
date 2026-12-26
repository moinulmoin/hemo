"""Read agent JSONL trace output and print one line per step with the first blocker.

Usage: python3 agent/trace_report.py TRACE.jsonl PLATFORM [SUMMARY.md] [TRACE.json]
Exit 0 when every step completed, 1 when a step failed or the output is truncated.
The optional summary path receives a short Markdown report for CI job summaries.
"""

import json
import sys
from pathlib import Path


def read_rows(path):
    rows = []
    for line in Path(path).read_text(encoding="utf8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def describe(rows, expected=None):
    failure = next((r for r in rows if "failure" in r), None)
    done = max((r.get("step", 0) for r in rows if "step" in r), default=0)
    if failure is not None:
        details = failure["failure"]
        step = details.get("step", "?")
        op = details.get("action", "?")
        control = details.get("control") or ""
        code = details.get("code", "?")
        message = details.get("message", "")
        return done, (step, op, control, code, message)
    if not rows:
        return 0, ("?", "run", "", "EmptyOutput", "no trace output recorded")
    if expected is not None and done < expected:
        return done, (done + 1, "?", "", "Truncated", f"stopped after {done}/{expected} steps without failure record")
    return done, None


def main():
    path, platform = Path(sys.argv[1]), sys.argv[2]
    summary_path = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    trace_path = Path(sys.argv[4]) if len(sys.argv) > 4 else None
    expected = len(json.loads(trace_path.read_text(encoding="utf8"))["steps"]) if trace_path and trace_path.exists() else None
    rows = read_rows(path) if path.exists() else []
    done, failure = describe(rows, expected)
    if failure is None:
        line = f"{platform}: library trace completed {done} steps"
    else:
        step, op, control, code, message = failure
        blocked = f"step {step} ({op} {control}): {code} {message}".rstrip()
        line = f"{platform}: library trace blocked at {blocked} after {done} steps"
    print(line)
    for row in rows:
        if "step" in row:
            print(f"  step {row['step']} {row['op']}: ok")
    if summary_path is not None:
        with summary_path.open("a", encoding="utf8") as out:
            if failure is not None:
                step, op, control, code, message = failure
                out.write(f"- **{platform}** library trace: blocked at step {step} "
                          f"(`{op}` targeting `{control}`) — {code}: {message}\n")
            else:
                out.write(f"- **{platform}** library trace: all {done} steps completed\n")
    return 0 if failure is None else 1


if __name__ == "__main__":
    sys.exit(main())
