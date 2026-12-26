"""Combine private raw JSONL without pooling machines, tasks or models."""

import argparse
import collections
import json
import math
import statistics
from pathlib import Path


def summaries(files):
    groups = collections.defaultdict(list)
    for file in files:
        for line in file.read_text().splitlines():
            r = json.loads(line)
            key = (r["platform"], r["machine"], r.get("model", ""), r.get("task", ""))
            app = r["app"]
            groups[key, r["metric"], app].append(
                (r["value"], r.get("error", {}).get("code"))
            )
            if r["platform"] == "agent":
                for k in ("turns", "tokens", "elapsed_ms"):
                    groups[key, k, app].append(
                        (r.get(k), r.get("error", {}).get("code"))
                    )
    data = {}
    for k, values in groups.items():
        nums = sorted(v for v, e in values if v is not None and not e)
        errors = collections.Counter(
            e or "Unknown" for v, e in values if v is None or e
        )
        median = (
            (statistics.mean if k[1] == "success_pct" else statistics.median)(nums)
            if nums
            else None
        )
        p95 = nums[math.ceil(0.95 * len(nums)) - 1] if len(nums) >= 20 else None
        data[k] = (len(nums), median, p95, errors)
    return data


def cell(n):
    return "—" if n is None else f"{n:,.3f}".rstrip("0").rstrip(".")


def report(data):
    print("# Private Notes comparison — NOT PUBLISHABLE\n")
    print(
        "Review raw samples and hardware before drawing conclusions. Lower is better except success. "
        "Scroll times are observed intervals, not rendering cost. Missing measurements are not zero."
    )
    for key in sorted({k[0] for k in data}):
        print("\n## " + " · ".join(filter(None, key)) + "\n")
        print("| Metric | App | n | Median / success rate | p95 | Gaps |")
        print("|---|---|---:|---:|---:|---|")
        losses = []
        for (group, metric, app), (n, median, p95, errors) in sorted(data.items()):
            if group != key:
                continue
            why = ", ".join(f"{e} ×{count}" for e, count in errors.items())
            print(f"| {metric} | {app} | {n} | {cell(median)} | {cell(p95)} | {why} |")
            base = data.get((key, metric, "blood"))
            if not base or base[1] is None or median is None or base[3] or errors:
                continue
            if metric in ("warm_ms", "cold_ms") and min(base[0], n) < 20:
                continue
            if median > base[1] if metric == "success_pct" else median < base[1]:
                losses.append(
                    f"{metric}: {app} {cell(median)} vs Blood {cell(base[1])}"
                )
        if losses:
            print("\nBlood trails in these samples (not a significance test):\n")
            for loss in losses:
                print("- " + loss)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("raw", type=Path, nargs="+")
    report(summaries(p.parse_args().raw))
