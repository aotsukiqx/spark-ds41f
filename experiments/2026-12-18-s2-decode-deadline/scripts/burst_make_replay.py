#!/usr/bin/env python3
"""Build the deterministic burst-replay load (4 long prompts) for the S2 window.

Same shape as the 2026-12-16/17 burst replay: prose at the sizes the production
burst accounted (170k, 262k, 322k, 267k tokens) generated from a fixed word list
and seed, sized in characters from 5.06 bytes/token. Token counts are NOT measured
here; burst_replay.py reports the real prompt_tokens per run.

usage: burst_make_replay.py OUT_DIR
Writes OUT_DIR/p1.txt .. p4.txt and OUT_DIR/manifest.json.
"""
import json
import os
import random
import sys
import time

OUT = sys.argv[1] if len(sys.argv) > 1 else "replay"
TARGETS = {"p1": 170_000, "p2": 262_000, "p3": 322_000, "p4": 267_000}
SEED = 20261216
BYTES_PER_TOKEN = 5.06

WORDS = """the model reads a long document and answers a question about it each paragraph adds
detail that later questions depend on a reader has to hold the whole text in mind at once
numbers names and dates recur across sections and the order in which they appear matters
some claims are stated early and only justified much later others are retracted the text is
plain so that nothing in it is easy to guess from the preceding words""".split()


def prose(n_chars, rng):
    out, n = [], 0
    while n < n_chars:
        w = rng.choice(WORDS)
        out.append(w if rng.random() > 0.08 else rng.choice(WORDS) + ".")
        n += len(out[-1]) + 1
    return " ".join(out)


os.makedirs(OUT, exist_ok=True)
rng = random.Random(SEED)
manifest = {"seed": SEED, "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": {}}
for name, tokens in TARGETS.items():
    path = os.path.join(OUT, name + ".txt")
    text = prose(int(tokens * BYTES_PER_TOKEN), rng)
    with open(path, "w") as handle:
        handle.write(text)
    manifest["files"][name] = {"path": path, "target_tokens": tokens, "chars": len(text)}
    print(f"{name}: target {tokens:>7} tokens, {len(text):>8} chars")
with open(os.path.join(OUT, "manifest.json"), "w") as handle:
    handle.write(json.dumps(manifest, indent=2) + "\n")
print("manifest:", os.path.join(OUT, "manifest.json"))
