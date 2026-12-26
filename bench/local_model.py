#!/usr/bin/env python3
"""Driver for a local Chat Completions server with token accounting."""

import json
import sys
import urllib.request

req = json.load(sys.stdin)
payload = {
    "model": req["model"],
    "messages": [
        {"role": "user", "content": req["prompt"] + "\n" + json.dumps(req["files"])}
    ],
    "max_completion_tokens": 1024,
    "temperature": 0,
}
request = urllib.request.Request(
    "http://127.0.0.1:8000/v1/chat/completions",
    data=json.dumps(payload).encode(),
    headers={"Content-Type": "application/json"},
)
with urllib.request.urlopen(request, timeout=req["timeout_s"]) as response:
    result = json.load(response)
try:
    answer = json.loads(result["choices"][0]["message"]["content"])
except (ValueError, TypeError):
    answer = None
print(
    json.dumps(
        {
            "model": result["model"],
            "machine": "local",
            "tokens": result["usage"]["total_tokens"],
            "turns": 1,
            "answer": answer,
        }
    )
)
