#!/usr/bin/env python3
"""HTTP workload driver for the S1 prefill-layer-weave probe window (E1-E4).

usage: python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_probe_driver.py OUT.json [URL]

Runs on the head node. Sends four concurrent deterministic short decode streams
(max_tokens=240, temperature 0), waits 1.5 s so they are decoding, then sends one
deterministic long prompt (target > 2 x 8,192 tokens so at least one woven
encoder-only chunk and one final chunk are scheduled beside the decoders).
Records every response (prompt/completion usage, finish reason, content and
reasoning content with their lengths/sha256, elapsed seconds) in OUT.json. The
same script is run on the control boot and on the weave probe boots;
weave_probe_report.py compares content and reasoning token-for-token (greedy)
and reads the probe JSONL files written to $SPARK_DS41F_WEAVE_PROBE_DIR by the
probe overlay.
"""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:8000"
DEFAULT_MODEL = "deepseek-v4.1-flash"
DECODERS = 4
DECODER_TOKENS = 240
LONG_TOKENS = 4
LONG_TARGET_TOKENS_APPROX = 26000
# Measured on the 1214 4-way serve: the earlier 78,000-char prompt tokenized to
# 15,391 tokens (~5.07 chars/token), so 5 chars/token puts ~26,000 tokens at
# 130,000 chars, inside the 16,000..40,000 gate and over three 8,192 chunks.
CHARS_PER_TOKEN_APPROX = 5


def long_prompt() -> str:
    """Deterministic prose sized for ~26,000 tokens (at least three 8,192 chunks)."""
    words = (
        "the quick brown fox jumps over the lazy dog while the careful engineer "
        "measures latency throughput and variance across four accelerated nodes"
    ).split()
    lines = []
    approx_chars = LONG_TARGET_TOKENS_APPROX * CHARS_PER_TOKEN_APPROX
    size = 0
    index = 0
    while size < approx_chars:
        line = f"Record {index:05d}: " + " ".join(
            words[(index + offset) % len(words)] for offset in range(12)
        )
        lines.append(line)
        size += len(line) + 1
        index += 1
    return "\n".join(lines) + "\nNow answer with one short sentence."


def post(url: str, model: str, name: str, prompt: str, max_tokens: int) -> dict:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": False,
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url + "/v1/chat/completions",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.monotonic()
    record = {
        "id": name,
        "kind": "long" if name == "long" else "decoder",
        "max_tokens": max_tokens,
        "ok": False,
    }
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            body = json.loads(response.read().decode("utf-8"))
        choice = (body.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        content = message.get("content")
        if not isinstance(content, str):
            content = "" if content is None else json.dumps(content, sort_keys=True)
        reasoning = message.get("reasoning_content")
        if reasoning is None:
            reasoning = message.get("reasoning")
        if not isinstance(reasoning, str):
            reasoning = "" if reasoning is None else json.dumps(reasoning, sort_keys=True)
        record.update(
            {
                "ok": True,
                "finish_reason": choice.get("finish_reason"),
                "usage": body.get("usage") or {},
                "content": content,
                "content_len": len(content),
                "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                "reasoning": reasoning,
                "reasoning_len": len(reasoning),
                "reasoning_sha256": hashlib.sha256(
                    reasoning.encode("utf-8")
                ).hexdigest(),
            }
        )
    except Exception as error:  # report the failure, the brief treats it as FAIL
        record["error"] = f"{type(error).__name__}: {error}"
        if isinstance(error, urllib.error.HTTPError):
            try:
                record["http_body"] = error.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
    record["secs"] = round(time.monotonic() - started, 3)
    return record


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.splitlines()[0])
        return 2
    out_path = argv[1]
    url = argv[2] if len(argv) == 3 else DEFAULT_URL
    results: dict[str, dict] = {}
    lock = threading.Lock()

    def worker(name: str, prompt: str, max_tokens: int) -> None:
        record = post(url, DEFAULT_MODEL, name, prompt, max_tokens)
        with lock:
            results[name] = record

    threads = [
        threading.Thread(
            target=worker,
            args=(
                f"decoder-{i}",
                f"Count in words from {i + 1} upward without stopping; keep the same wording each run.",
                DECODER_TOKENS,
            ),
            daemon=True,
        )
        for i in range(DECODERS)
    ]
    started = time.monotonic()
    for thread in threads:
        thread.start()
    time.sleep(1.5)
    long_thread = threading.Thread(
        target=worker, args=("long", long_prompt(), LONG_TOKENS), daemon=True
    )
    long_thread.start()
    for thread in threads:
        thread.join()
    long_thread.join()

    ordered = [results[key] for key in sorted(results)]
    document = {
        "url": url,
        "model": DEFAULT_MODEL,
        "wall_secs": round(time.monotonic() - started, 3),
        "results": ordered,
    }
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(json.dumps({
        "out": out_path,
        "wall_secs": document["wall_secs"],
        "results": [
            {
                "id": item["id"],
                "ok": item["ok"],
                "secs": item["secs"],
                "prompt_tokens": (item.get("usage") or {}).get("prompt_tokens"),
                "completion_tokens": (item.get("usage") or {}).get("completion_tokens"),
                "content_len": item.get("content_len"),
                "content_sha256": item.get("content_sha256"),
                "reasoning_len": item.get("reasoning_len"),
                "reasoning_sha256": item.get("reasoning_sha256"),
                "error": item.get("error"),
            }
            for item in ordered
        ],
    }, sort_keys=True))
    return 0 if all(item["ok"] for item in ordered) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
