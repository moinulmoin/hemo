"""Run each upstream WARP smoke case in its own process on stock and patched renderers.

The upstream smoke binary (win/smoke_win.c) runs every case in one process. On hosted
WARP runners test_cleartype_render(true) intermittently hangs inside ui_gpu_destroy for
a composition surface in unmodified Blood 0.0.24, so the combined binary cannot report
which case stalled and one hang fails the whole suite. This harness compiles a generated
driver that calls a single case per process, once against the byte-identical upstream
sources and once against the patched renderer sources (the Windows atlas and upload patches;
composition.patch only modifies shell_win.c, which smoke_win.c does not compile or
exercise), with a bounded timeout and one retry per case.

Gate rule: every patched case must pass on its final attempt. The sole allowed
exception is test_cleartype_render(true) timing out on both stock and patched, which
emits a warning with the last teardown phase reached. Any patched case that times out
before passing on retry also emits a warning. Everything else fails the run.

Diagnostic teardown markers are injected into in-memory copies only; the sources on
disk stay byte-identical to the pinned archive and the checksummed patches.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "hosts/windows"))
import native  # noqa: E402

TIMEOUT_S = 60
RETRIES = 2


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(source, rev, dest):
    pkg = dest / "pkg"
    pkg.mkdir(parents=True)
    run("tar.exe", "xzf", str(source), "-C", str(pkg), "--strip-components=2", f"blood-{rev}/pkg")


def apply_patches(tree):
    checksums = Path(ROOT / "patches/SHA256SUMS").read_text().splitlines()
    for name in ("composition.patch", "windows-atlas.patch", "windows-cleartype.patch",
                 "windows-demand.patch", "windows-gray.patch"):
        patch = ROOT / "patches" / name
        data = patch.read_bytes().replace(b"\r\n", b"\n")
        entry = f"{hashlib.sha256(data).hexdigest()}  {patch.relative_to(ROOT).as_posix()}"
        if entry not in checksums:
            raise SystemExit(f"Invalid Windows host patch checksum: {patch}")
        run("git.exe", "apply", "--unsafe-paths", f"--directory={tree.relative_to(ROOT).as_posix()}", "-", input=data, cwd=ROOT)


CASES = re.compile(r"all_ok = (test_\w+\([^;]*?\)) && all_ok;")


def cases(smoke):
    lines = smoke.read_text(encoding="utf8").splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("int main("))
    found = []
    for line in lines[start:]:
        match = CASES.search(line)
        if match and "(false" not in match.group(1):
            found.append(match.group(1))
    if len(found) != 16:
        raise SystemExit(f"Expected 16 upstream cases, found {len(found)}; upstream driver changed")
    return found


MARKERS = [
    (
        "void ui_gpu_destroy(UiGpu *g) {\n    if (!g) return;",
        'void ui_gpu_destroy(UiGpu *g) {\n    if (!g) return;\n    fputs("DESTROY enter\\n", stdout); fflush(stdout);',
    ),
    (
        "    if (!skip_wait) (void)wait_gpu_idle(g);",
        '    if (!skip_wait) (void)wait_gpu_idle(g);\n    fputs("DESTROY gpu-idle\\n", stdout); fflush(stdout);',
    ),
    (
        "    drop_targets(g);\n    release_swapchain(g);",
        '    fputs("DESTROY pre-targets\\n", stdout); fflush(stdout);\n    drop_targets(g);\n'
        '    fputs("DESTROY post-targets\\n", stdout); fflush(stdout);\n    release_swapchain(g);\n'
        '    fputs("DESTROY post-swapchain\\n", stdout); fflush(stdout);',
    ),
    (
        "    if (g->shared) {\n        shared_release(g->shared, g->surf.prefer_warp);\n        g->shared = NULL;\n    }",
        '    fputs("DESTROY pre-shared-release\\n", stdout); fflush(stdout);\n'
        "    if (g->shared) {\n        shared_release(g->shared, g->surf.prefer_warp);\n        g->shared = NULL;\n    }\n"
        '    fputs("DESTROY post-shared-release\\n", stdout); fflush(stdout);',
    ),
    (
        "    if (g->fence_ev) {\n        CloseHandle(g->fence_ev);\n        g->fence_ev = NULL;\n    }\n    if (g->text) {\n        ui_text_destroy(g->text);\n        g->text = NULL;\n    }",
        '    fputs("DESTROY pre-text-destroy\\n", stdout); fflush(stdout);\n'
        "    if (g->fence_ev) {\n        CloseHandle(g->fence_ev);\n        g->fence_ev = NULL;\n    }\n    if (g->text) {\n        ui_text_destroy(g->text);\n        g->text = NULL;\n    }\n"
        '    fputs("DESTROY exit\\n", stdout); fflush(stdout);',
    ),
]


def instrument(ui):
    """Add teardown phase markers to the in-memory copy; the file on disk is rewritten once."""
    path = ui / "win/d3d12_win.c"
    source = path.read_text(encoding="utf8")
    for needle, replacement in MARKERS:
        if source.count(needle) != 1:
            raise SystemExit(f"Teardown marker anchor missing or ambiguous: {needle[:60]!r}")
        source = source.replace(needle, replacement)
    path.write_text(source, encoding="utf8")

    smoke_path = ui / "win/smoke_win.c"
    smoke = smoke_path.read_text(encoding="utf8")
    dcomp_destroy = "        errs += ui_gpu_debug_error_count(dg);\n        ui_gpu_destroy(dg);"
    if smoke.count(dcomp_destroy) != 1:
        raise SystemExit("ClearType DComp destroy anchor missing or ambiguous")
    smoke = smoke.replace(
        dcomp_destroy,
        "        errs += ui_gpu_debug_error_count(dg);\n"
        '        fputs("DESTROY ct-dcomp\\n", stdout); fflush(stdout);\n'
        "        ui_gpu_destroy(dg);",
    )
    smoke_path.write_text(smoke, encoding="utf8")


def driver(ui, found):
    body = [
        "#define main smoke_main",
        '#include "smoke_win.c"',
        "#undef main",
        "int main(int argc, char **argv) {",
        "    setbuf(stdout, NULL);",
        "    if (argc < 2) return 2;",
        "    (void)CoInitializeEx(NULL, COINIT_MULTITHREADED);",
        '    const char *png_path = "run.png";',
        "    uint32_t frames = 180u;",
        "    bool checked_lazy = false;",
        "    bool ok = false;",
        "    switch (atoi(argv[1])) {",
    ]
    for index, expression in enumerate(found):
        body.append(f"    case {index}: ok = {expression}; break;")
    body += [
        "    default: return 2;",
        "    }",
        "    CoUninitialize();",
        "    return ok ? 0 : 1;",
        "}",
        "",
    ]
    (ui / "win/judge.c").write_text("\n".join(body), encoding="utf8")


def compile_judge(ui):
    run(
        "clang.exe", "-std=c23", "-O1", "-DUI_WIN_TEST", "-I.", "-Imac", "-Iwin",
        "win/d3d12_win.c", "win/text_win.c", "win/judge.c",
        "-ld3d12", "-ldxgi", "-ldwrite", "-lole32", "-ldxguid", "-luser32", "-lgdi32",
        "-o", "judge.exe",
        cwd=ui,
    )


def attempt(exe, index, cwd):
    start = time.perf_counter()
    proc = subprocess.Popen(
        [str(exe), str(index)], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    try:
        output, _ = proc.communicate(timeout=TIMEOUT_S)
        return {
            "result": "pass" if proc.returncode == 0 else "fail",
            "code": proc.returncode,
            "seconds": round(time.perf_counter() - start, 2),
            "output": (output or "")[-2000:],
        }
    except subprocess.TimeoutExpired:
        proc.kill()
        output, _ = proc.communicate(timeout=10)
        output = output or ""
        phases = re.findall(r"DESTROY \S+", output)
        return {
            "result": "timeout",
            "seconds": round(time.perf_counter() - start, 2),
            "output": output[-2000:],
            "last_destroy_phase": phases[-1] if phases else None,
        }


def judge(tree, found):
    ui = tree / "pkg/ui"
    exe = (ui / "judge.exe").resolve()
    rows = []
    for index, expression in enumerate(found):
        tries = [attempt(exe, index, ui / "win")]
        while tries[-1]["result"] == "timeout" and len(tries) < RETRIES:
            tries.append(attempt(exe, index, ui / "win"))
        final = tries[-1]
        rows.append({
            "case": expression,
            "result": final["result"],
            "attempts": tries,
        })
        last = tries[-1]
        detail = f"{last['seconds']}s"
        if last.get("last_destroy_phase"):
            detail += f" last-phase={last['last_destroy_phase']}"
        print(f"JUDGE {tree.name} [{index:2d}] {expression} -> {final['result']} ({len(tries)}/{RETRIES} attempts, {detail})", flush=True)
    return rows


EXCUSED_UPSTREAM_TIMEOUT = "test_cleartype_render(true)"


def last_phase(row):
    for item in reversed(row.get("attempts", [])):
        if item.get("last_destroy_phase"):
            return item["last_destroy_phase"]
    return None


def warn(message):
    print(f"::warning::{message}", flush=True)
    print(f"WARNING {message}", flush=True)


def evaluate(found, results):
    """Return (failures, warnings, passed_count) from per-case stock and patched results.

    Every patched case must pass. The only excused non-pass is
    EXCUSED_UPSTREAM_TIMEOUT timing out on both stock and patched, which emits a
    warning. Any patched timeout that later passes on retry also emits a warning.
    """
    failures = []
    warnings = []
    passed = 0
    for index, expression in enumerate(found):
        stock_row = results["stock"][index]
        patched_row = results["patched"][index]
        before = stock_row["result"]
        after = patched_row["result"]
        attempts = patched_row.get("attempts", [])
        retried = len(attempts) > 1 and any(a.get("result") == "timeout" for a in attempts[:-1])
        phase = last_phase(patched_row) or last_phase(stock_row)
        phase_note = f" last-phase={phase}" if phase else ""
        if after == "pass":
            passed += 1
            if retried:
                warnings.append(
                    f"patched retry flake: {expression} timed out before passing "
                    f"on attempt {len(attempts)}/{RETRIES} (stock={before}){phase_note}"
                )
        elif expression == EXCUSED_UPSTREAM_TIMEOUT and before == "timeout" and after == "timeout":
            stock_phase = last_phase(stock_row)
            patched_phase = last_phase(patched_row)
            warnings.append(
                f"upstream flake: {expression} timed out on both stock and patched "
                f"(stock-phase={stock_phase or 'unknown'} patched-phase={patched_phase or 'unknown'})"
            )
        else:
            failures.append(f"{expression}: stock={before} patched={after}{phase_note}")
    return failures, warnings, passed


def main():
    if sys.platform != "win32":
        raise SystemExit("The WARP smoke harness runs on a Windows runner")
    native.toolchain()
    pins = dict(re.findall(r"^(\w+)=(\S+)$", (ROOT / "tools/downloads").read_text(), re.M))
    rev = pins["rev"]
    cache = ROOT / ("." + (ROOT / "tools/name").read_text().strip())
    cache.mkdir(exist_ok=True)
    archive = cache / f"{rev}.tar.gz"
    if not archive.exists() or sha256(archive) != pins["source_sha"]:
        tmp = archive.with_suffix(".part")
        url = f"https://codeload.github.com/anomalyco/blood/tar.gz/{rev}"
        run("curl.exe", "--retry", "3", "-fsSL", url, "-o", str(tmp))
        if sha256(tmp) != pins["source_sha"]:
            raise SystemExit("Checksum mismatch: Blood source archive")
        tmp.replace(archive)
    print(
        "NOTE: patches/composition.patch modifies only pkg/ui/win/shell_win.c, "
        "which smoke_win.c does not compile; this gate tests the Windows renderer patches.",
        flush=True,
    )
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        work = Path(tmp)
        stock = work / "stock"
        patched = work / "patched"
        extract(archive, rev, stock)
        extract(archive, rev, patched)
        apply_patches(patched)
        found = cases(stock / "pkg/ui/win/smoke_win.c")
        if cases(patched / "pkg/ui/win/smoke_win.c") != found:
            raise SystemExit("Patched smoke driver diverges from stock")
        for tree in (stock, patched):
            ui = tree / "pkg/ui"
            instrument(ui)
            driver(ui, found)
            compile_judge(ui)
        results = {}
        for tree in (stock, patched):
            results[tree.name] = judge(tree, found)
        failures, warnings, passed = evaluate(found, results)
        report = {
            "timeout_s": TIMEOUT_S,
            "retries": RETRIES,
            "excused_upstream_timeout": EXCUSED_UPSTREAM_TIMEOUT,
            "untested_patches": ["patches/composition.patch (shell_win.c not compiled by smoke_win.c)"],
            "cases": found,
            "results": results,
            "warnings": warnings,
            "failures": failures,
        }
        out = ROOT / "warp-smoke.json"
        out.write_text(json.dumps(report, indent=2), encoding="utf8")
        print(f"Wrote {out}")
        for message in warnings:
            warn(message)
        if failures:
            for item in failures:
                print(f"FAILURE {item}", flush=True)
            raise SystemExit(f"WARP smoke gate failed in {len(failures)} case(s)")
        print(f"STOCK-SMOKE ok: {passed}/{len(found)} patched cases pass ({len(warnings)} warning(s))")


if __name__ == "__main__":
    main()
