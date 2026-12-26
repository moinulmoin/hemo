"""Fast offline regression checks for scoring and metric parsing."""

import json
import tempfile
from pathlib import Path

import android
import report

import agent


def check():
    for app in agent.FILES:
        for task in agent.TASKS:
            assert not agent.grade(agent.request(app, task, "test"), [])
    req = agent.request("expo", "save", "test")
    req["files"] = {"ui": '<Button accessibilityLabel="Save">Save</Button>'}
    answer = [["ui", 1, '<Button accessibilityLabel="Commit">Commit</Button>']]
    result = {
        "machine": "test",
        "model": "test",
        "turns": 1,
        "tokens": 64,
        "answer": answer,
    }
    assert agent.score(req, result, 1)["value"] == 100
    assert agent.score(req, result, 91)["value"] == 0
    assert agent.score(req, {**result, "turns": 2}, 1)["value"] == 0
    assert not agent.grade(
        req, [["ui", 1, '<Button accessibilityLabel="Save">Commit</Button>']]
    )
    assert android.pss(
        "** MEMINFO in pid 2 [app] **\n TOTAL PSS: 2\n** MEMINFO in pid 3 [app:x] **\n TOTAL 3"
    ) == {2: 2048, 3: 3072}
    assert android.intervals(
        android.presentations(
            "1 2 3\n1 9223372036854775807 3\n1 1000002 3\n1 3000002 3"
        )
    ) == [1, 2]
    jobs = list(android.schedule(["a", "b"], 42))
    assert len(set(jobs)) == len(jobs) == 80
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.jsonl"
        rows = [
            {
                "machine": "m",
                "platform": "linux",
                "app": "blood",
                "metric": "warm_ms",
                "value": n,
            }
            for n in range(1, 21)
        ]
        rows.append({**rows[0], "value": None, "error": {"code": "Timeout"}})
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))
        assert list(report.summaries([path]).values()) == [
            (20, 10.5, 19, {"Timeout": 1})
        ]


if __name__ == "__main__":
    check()
