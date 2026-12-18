#!/usr/bin/env python3
"""HTTP workload driver for the S1 tier x weave probe window (8192/2048 x on/off).

usage: python3 experiments/2026-12-18-s1-layer-slice-mvp/scripts/weave_tier_driver.py OUT.json [URL]

Runs on the head node. Uses the same prompt set and request sequence as
weave_probe_driver.py: four concurrent deterministic short decode streams
(max_tokens=240, temperature 0), waits 1.5 s so they are decoding, then sends
one deterministic long prompt (target > 2 x 8,192 tokens so at least one woven
encoder-only chunk and one final chunk are scheduled beside the decoders).

Differences from weave_probe_driver.py (kept unchanged for the round 1-5 record):
- the four decoder requests are streamed (SSE, stream_options.include_usage)
  so this driver itself records, per decoder request, first_token_s (request
  start to first content/reasoning delta) and max_token_gap_ms (largest gap
  between consecutive token-bearing delta chunks; per streamed chunk, added
  token_chunks lets the report compare with completion_tokens);
- the long request stays non-streaming, as in round 5, and still records
  prompt/completion usage, content/reasoning hashes and wall seconds.

Records every response in OUT.json. The same script runs on all four boots, so
the per-request timing口径 is identical across arms. The report script compares
greedy content/reasoning hashes and usage of each weave arm request by request
against its same-tier noweave arm, and reads the probe JSONL files written to
$SPARK_DS41F_WEAVE_PROBE_DIR by the probe overlay.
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
    """Deterministic prose sized for ~26,000 tokens (same as weave_probe_driver.py)."""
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


def decoder_prompt(index: int) -> str:
    return (
        f"Count in words from {index + 1} upward without stopping; "
        "keep the same wording each run."
    )


def _record_identity(record: dict, content: str, reasoning: str) -> None:
    record.update(
        {
            "content": content,
            "content_len": len(content),
            "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "reasoning": reasoning,
            "reasoning_len": len(reasoning),
            "reasoning_sha256": hashlib.sha256(reasoning.encode("utf-8")).hexdigest(),
        }
    )


def post_stream(
    url: str, model: str, name: str, prompt: str, max_tokens: int
) -> dict:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": max_tokens,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url + "/v1/chat/completions",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    record: dict = {
        "id": name,
        "kind": "decoder",
        "max_tokens": max_tokens,
        "ok": False,
        "first_token_s": None,
        "max_token_gap_ms": None,
        "token_chunks": 0,
    }
    content_parts: list[str] = []
    reasoning_parts: list[str] = []
    token_times: list[float] = []
    usage: dict = {}
    finish_reason = None
    try:
        with urllib.request.urlopen(request, timeout=900) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data: "):
                    continue
                event_text = line[6:]
                if event_text == "[DONE]":
                    break
                event = json.loads(event_text)
                if event.get("usage"):
                    usage = event["usage"]
                choices = event.get("choices") or []
                if not choices:
                    continue
                choice = choices[0] or {}
                if choice.get("finish_reason") is not None:
                    finish_reason = choice.get("finish_reason")
                delta = choice.get("delta") or {}
                content = delta.get("content")
                content = content if isinstance(content, str) else ""
                reasoning = delta.get("reasoning_content")
                if reasoning is None:
                    reasoning = delta.get("reasoning")
                reasoning = reasoning if isinstance(reasoning, str) else ""
                if content or reasoning:
                    now = time.perf_counter()
                    token_times.append(now)
                    if content:
                        content_parts.append(content)
                    if reasoning:
                        reasoning_parts.append(reasoning)
        content_text = "".join(content_parts)
        reasoning_text = "".join(reasoning_parts)
        record.update(
            {
                "ok": True,
                "finish_reason": finish_reason,
                "usage": usage,
                "token_chunks": len(token_times),
                "first_token_s": (
                    round(token_times[0] - started, 4) if token_times else None
                ),
                "max_token_gap_ms": (
                    round(
                        max(
                            (later - earlier) * 1000.0
                            for earlier, later in zip(token_times, token_times[1:])
                        ),
                        2,
                    )
                    if len(token_times) >= 2
                    else None
                ),
            }
        )
        _record_identity(record, content_text, reasoning_text)
    except Exception as error:  # report the failure, the brief treats it as FAIL
        record["error"] = f"{type(error).__name__}: {error}"
        if isinstance(error, urllib.error.HTTPError):
            try:
                record["http_body"] = error.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
        _record_identity(record, "".join(content_parts), "".join(reasoning_parts))
    record["secs"] = round(time.perf_counter() - started, 3)
    return record


def post_plain(
    url: str, model: str, name: str, prompt: str, max_tokens: int
) -> dict:
    """Non-streaming request (the long prompt), matching weave_probe_driver.py."""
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
    started = time.perf_counter()
    record: dict = {
        "id": name,
        "kind": "long" if name == "long" else "decoder",
        "max_tokens": max_tokens,
        "ok": False,
        "first_token_s": None,
        "max_token_gap_ms": None,
        "token_chunks": None,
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
            }
        )
        _record_identity(record, content, reasoning)
    except Exception as error:  # report the failure, the brief treats it as FAIL
        record["error"] = f"{type(error).__name__}: {error}"
        if isinstance(error, urllib.error.HTTPError):
            try:
                record["http_body"] = error.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
        _record_identity(record, "", "")
    record["secs"] = round(time.perf_counter() - started, 3)
    return record


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.splitlines()[0])
        return 2
    out_path = argv[1]
    url = argv[2] if len(argv) == 3 else DEFAULT_URL
    results: dict[str, dict] = {}
    lock = threading.Lock()

    def decoder_worker(index: int) -> None:
        name = f"decoder-{index}"
        record = post_stream(
            url, DEFAULT_MODEL, name, decoder_prompt(index), DECODER_TOKENS
        )
        with lock:
            results[name] = record

    def long_worker() -> None:
        record = post_plain(
            url, DEFAULT_MODEL, "long", long_prompt(), LONG_TOKENS
        )
        with lock:
            results["long"] = record

    threads = [
        threading.Thread(target=decoder_worker, args=(index,), daemon=True)
        for index in range(DECODERS)
    ]
    started = time.perf_counter()
    for thread in threads:
        thread.start()
    time.sleep(1.5)
    long_thread = threading.Thread(target=long_worker, daemon=True)
    long_thread.start()
    for thread in threads:
        thread.join()
    long_thread.join()

    ordered = [results[key] for key in sorted(results)]
    document = {
        "url": url,
        "model": DEFAULT_MODEL,
        "wall_secs": round(time.perf_counter() - started, 3),
        "results": ordered,
    }
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(
        json.dumps(
            {
                "out": out_path,
                "wall_secs": document["wall_secs"],
                "results": [
                    {
                        "id": item["id"],
                        "ok": item["ok"],
                        "secs": item["secs"],
                        "first_token_s": item.get("first_token_s"),
                        "max_token_gap_ms": item.get("max_token_gap_ms"),
                        "token_chunks": item.get("token_chunks"),
                        "prompt_tokens": (item.get("usage") or {}).get("prompt_tokens"),
                        "completion_tokens": (item.get("usage") or {}).get(
                            "completion_tokens"
                        ),
                        "content_len": item.get("content_len"),
                        "content_sha256": item.get("content_sha256"),
                        "reasoning_len": item.get("reasoning_len"),
                        "reasoning_sha256": item.get("reasoning_sha256"),
                        "error": item.get("error"),
                    }
                    for item in ordered
                ],
            },
            sort_keys=True,
        )
    )
    return 0 if all(item["ok"] for item in ordered) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
