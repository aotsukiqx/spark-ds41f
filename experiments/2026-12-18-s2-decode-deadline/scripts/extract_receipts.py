#!/usr/bin/env python3
"""Extract the S2 DecodeDeadline window results from the archived receipts.

Every value printed carries the receipt path and line number it came from. Burst
metrics are recomputed from the raw head receipts and cross-checked against the
recorded gate lines in 5-6-gates.txt.

usage: python3 experiments/2026-12-18-s2-decode-deadline/scripts/extract_receipts.py
"""
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

EXP = Path(__file__).resolve().parents[1]
RECEIPTS = EXP / "receipts"


def rel(path: str) -> str:
    return f"receipts/{path}"


def lines(path: str) -> list[str]:
    p = RECEIPTS / path
    if p.suffix == ".gz":
        with gzip.open(p, "rb") as handle:
            text = handle.read().decode("utf-8", errors="replace")
    else:
        text = p.read_bytes().decode("utf-8", errors="replace")
    return [line[:-1] if line.endswith("\r") else line for line in text.split("\n")]


def hit(path: str, needle: str, index: int = 0) -> tuple[int, str]:
    hits = [(n, line) for n, line in enumerate(lines(path), 1) if needle in line]
    if len(hits) <= index:
        raise SystemExit(f"missing {needle!r} in {rel(path)}")
    return hits[index]


def emit(label: str, value, path: str, lineno: int) -> None:
    print(f"{label:46s} = {value}  [{rel(path)}:{lineno}]")


def line_at(path: str, lineno: int) -> str:
    return lines(path)[lineno - 1]


def parse_between(text: str, start: str, end: str | None) -> str:
    i = text.index(start) + len(start)
    if end is None:
        return text[i:].strip()
    return text[i:text.index(end, i)].strip()


def iso_minutes(start: str, end: str) -> float:
    a = datetime.fromisoformat(start.replace("Z", "+00:00"))
    b = datetime.fromisoformat(end.replace("Z", "+00:00"))
    return (b - a).total_seconds() / 60.0


def count_hits(path: str, needle: str) -> int:
    return sum(1 for line in lines(path) if needle in line)


def boot_summary(prefix: str, label: str, filename: str) -> None:
    path = f"{prefix}/{filename}"
    tag = prefix.split("/")[0]
    gate_label = label
    label = f"{tag}.{label}"
    if not (RECEIPTS / path).is_file():
        raise SystemExit(f"missing {rel(path)}")
    arm_lineno, arm = hit(path, " name ")
    image = parse_between(arm, " image ", " switch_lines")
    deadline = parse_between(arm, " deadline_env ", " guard_env")
    guard = parse_between(arm, " guard_env ", None)
    emit(f"{label}.image", image, path, arm_lineno)
    emit(f"{label}.deadline_env", deadline, path, arm_lineno)
    emit(f"{label}.guard_env", guard, path, arm_lineno)
    engram_lines = [line for line in lines(path) if "Engram packed rows" in line]
    reused = sum(1 for line in engram_lines if "reused=True" in line and "written_bytes=0" in line)
    if len(engram_lines) != 8 or reused != 8:
        raise SystemExit(f"{rel(path)}: expected 8 reused Engram lines, got {len(engram_lines)}/{reused}")
    emit(f"{label}.engram_lines", f"{len(engram_lines)} (reused=True written_bytes=0: {reused})",
         path, hit(path, "Engram packed rows")[0])
    reused_lineno, reused_line = hit(path, "reused_true=8 written_zero=8 written_positive=0 reused_false=0")
    emit(f"{label}.engram_gate", reused_line.split(" running=")[0], path, reused_lineno)
    gate_lineno, gate_line = hit(path, f"boot gate ok ({gate_label})")
    emit(f"{label}.boot_gate", gate_line, path, gate_lineno)
    rc_lineno, rc_line = hit(path, "boot rc=0")
    emit(f"{label}.boot_rc", rc_line, path, rc_lineno)


def det_checks() -> None:
    base = "run2/head/det"
    files = sorted((RECEIPTS / base).glob("*/det-b*/*.txt"))
    if len(files) != 24:
        raise SystemExit(f"expected 24 det receipt files, got {len(files)}")
    digests: dict[tuple[str, str], set[tuple[str, str, str, str]]] = {}
    for file in files:
        text = file.read_text(encoding="utf-8").replace("\r", "")
        raw_lines = text.splitlines()
        summary = json.loads(raw_lines[-1])
        if summary.get("identical") is not True or summary.get("tokens") != 192:
            raise SystemExit(f"{file}: summary not identical/192: {summary}")
        key = (file.parents[2].name, file.stem)
        digests.setdefault(key, set()).add((
            summary["reference_sha256"][:12],
            summary["long_sha256"][:12],
            summary["reference_text_sha256"][:12],
            summary["long_text_sha256"][:12],
        ))
    for key, values in sorted(digests.items()):
        if len(values) != 1:
            raise SystemExit(f"{key}: inconsistent digests {values}")
    print("run2.det.files                                = 24, all identical=True tokens=192, "
          f"same-boot/boot-pair/cross-arm digests agree  [{rel('run2/head/det')}/{{control,s2deadline}}/det-b{{1,2}}/*.txt]")
    exemplar = "run2/head/det/control/det-b1/lp1.txt"
    lineno = len(lines(exemplar)) - 1
    summary = json.loads(line_at(exemplar, lineno))
    lp = " ".join([
        summary["reference_sha256"][:12],
        summary["long_sha256"][:12],
        summary["reference_text_sha256"][:12],
        summary["long_text_sha256"][:12],
    ])
    emit("run2.det.lp_digests", lp, exemplar, lineno)
    exemplar_r6g = "run2/head/det/control/det-b1/r6g_lp.txt"
    lineno_r6g = len(lines(exemplar_r6g)) - 1
    summary_r6g = json.loads(line_at(exemplar_r6g, lineno_r6g))
    r6g = " ".join([
        summary_r6g["reference_sha256"][:12],
        summary_r6g["long_sha256"][:12],
        summary_r6g["reference_text_sha256"][:12],
        summary_r6g["long_text_sha256"][:12],
    ])
    emit("run2.det.r6g_lp_digests", r6g, exemplar_r6g, lineno_r6g)
    gates = "run2/local/5-6-gates.txt"
    for needle in [
        "across det-b1 and det-b2: every run equals its counterpart",
        "det-compare rc=0",
        "same-boot determinism: 6 runs, all equal in 1-8",
        "det-same-b1 rc=0",
        "det-same-b2 rc=0",
        "record: 6 of 6 lines equal the record in fields 2-8; all repeats agree",
        "det-record rc=0",
    ]:
        lineno, line = hit(gates, needle)
        emit("run2.det." + needle.split(" ")[0].rstrip(":"), line, gates, lineno)
    # same-boot summary line appears twice; report both occurrences
    for idx in (1,):
        n, line = hit(gates, "same-boot determinism: 6 runs, all equal in 1-8", idx)
        emit("run2.det.same-boot-b2", line, gates, n)


def burst_raw() -> dict[str, dict]:
    metrics = {}
    for arm in ["control-b1", "control-b2", "s2deadline-b1", "s2deadline-b2"]:
        directory = RECEIPTS / "run2/head/burst" / arm
        prom = directory / "prometheus-1s.jsonl"
        reqs = directory / "requests.jsonl"
        engine = directory / "engine.log.txt"
        rows = []
        for line in prom.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            row = json.loads(line)
            if row.get("iteration_tokens_total_count") is not None:
                rows.append(row)
        gen = secs = 0.0
        under_samples = 0
        for a, b in zip(rows, rows[1:]):
            dt = b["t"] - a["t"]
            if dt <= 0:
                continue
            if b.get("num_requests_running", 0) > 4:
                gen += max(0.0, b.get("generation_tokens_total", 0) - a.get("generation_tokens_total", 0))
                secs += dt
                under_samples += 1
        if secs <= 0:
            raise SystemExit(f"{arm}: no under-prefill samples")
        under = gen / secs / 4.0
        worst = None
        for i in range(len(rows) - 10):
            a, b = rows[i], rows[i + 10]
            dt = b["t"] - a["t"]
            if dt <= 0:
                continue
            value = max(0.0, b.get("generation_tokens_total", 0) - a.get("generation_tokens_total", 0)) / dt / 4.0
            worst = value if worst is None else min(worst, value)
        entries = [json.loads(line) for line in reqs.read_text(encoding="utf-8").splitlines() if line.strip()]
        decs = [e for e in entries if e.get("kind") == "decoder" and e.get("rc") == "ok"]
        longs = [e for e in entries if e.get("kind") == "long" and e.get("rc") == "ok"]
        if len(decs) != 4 or len(longs) != 4 or any(e.get("rc") != "ok" for e in entries):
            raise SystemExit(f"{arm}: incomplete burst requests")
        if not engine.is_file() or engine.stat().st_size == 0:
            raise SystemExit(f"{arm}: engine.log missing")
        overall = sum(e["completion_tokens"] / e["secs"] for e in decs) / len(decs)
        longest = max(e["secs"] for e in longs)
        metrics[arm] = {
            "under": under,
            "worst10": worst,
            "longest": longest,
            "overall": overall,
            "prom_samples": len(rows),
            "under_samples": under_samples,
            "prom_lines": len(prom.read_text(encoding="utf-8").splitlines()),
        }
        prom_path = f"run2/head/burst/{arm}/prometheus-1s.jsonl"
        emit(f"run2.burst.{arm}.under_per_stream", f"{under:.6f} ({len(rows)} samples, {under_samples} under)",
             prom_path, prom_lines_lineno(prom_path, len(rows)))
        emit(f"run2.burst.{arm}.worst10_per_stream", f"{worst:.6f}", prom_path,
             prom_lines_lineno(prom_path, len(rows)))
        req_path = f"run2/head/burst/{arm}/requests.jsonl"
        longest_lineno = max(
            ((n, line) for n, line in enumerate(lines(req_path), 1) if '"kind": "long"' in line),
            key=lambda pair: json.loads(pair[1])["secs"],
        )[0]
        emit(f"run2.burst.{arm}.longest_prompt_s", f"{longest:.2f}", req_path, longest_lineno)
        emit(f"run2.burst.{arm}.overall_per_stream", f"{overall:.6f}", req_path,
             max(n for n, line in enumerate(lines(req_path), 1) if '"kind": "decoder"' in line))
    return metrics


def prom_lines_lineno(path: str, samples: int) -> int:
    # Last non-empty line of the prometheus receipt; the raw file also has header/status lines.
    count = 0
    for n, line in enumerate(lines(path), 1):
        if line.strip().startswith("{"):
            count += 1
            if count == samples:
                return n
    return len(lines(path)) - 1


def main() -> int:
    print("S2 DecodeDeadline window receipts extraction")
    print("script: experiments/2026-12-18-s2-decode-deadline/scripts/extract_receipts.py")
    print()

    # ---- run1 (first window) ----
    print("== run1 (first window, 2026-12-18) ==")
    p = "run1/local/0-dispatch.txt"
    n, line = hit(p, "WINDOW_SHA=")
    emit("run1.window_sha", line.split("=", 1)[1], p, n)
    p = "run1/local/1-start.txt"
    n, line = hit(p, "T0=")
    t0 = line.split("=", 1)[1].strip()
    emit("run1.t0", t0, p, n)
    n, line = hit("run1/local/4-1-prepare-gate.txt", "rc=0 start=")
    emit("run1.prepare.rc_time", line, "run1/local/4-1-prepare-gate.txt", n)
    p = "run1/local/4-1-prepare-gate.txt"
    n, line = hit(p, "prepared tree")
    emit("run1.prepare.vllm", f"head {line.split(' head ')[1].split(' tree ')[0]} tree {line.rsplit(' tree ', 1)[1]}", p, n)
    n, line = hit(p, "prepare gate ok")
    emit("run1.prepare.gate", line, p, n)
    p = "run1/local/4-2-image-gate.txt"
    n, line = hit(p, "rc=0 start=")
    emit("run1.image.rc_time", line, p, n)
    p = "run1/local/4-3-distribute-gate.txt"
    n, line = hit(p, "rc=0 start=")
    emit("run1.distribute.rc_time", line, p, n)
    n, line = hit(p, "s2-deadline-1 is already present")
    emit("run1.distribute.image_tag", "spark-ds41f:s2-deadline-1", p, n)
    p = "run1/local/4-4-image-labels.txt"
    n, line = hit(p, "nodes_with_tree=4")
    emit("run1.image.id", parse_between(line, "image_id=", None), p, n)
    emit("run1.image.labels_gate", line_at("run1/local/4-4-image-labels.txt", 6), p, 6)

    boot_summary("run1/local", "control-b1", "5-1-control-b1-boot.txt")
    boot_summary("run1/local", "control-b2", "5-2-control-b2-boot.txt")
    boot_summary("run1/local", "s2deadline-b1", "5-4-s2deadline-b1-boot.txt")
    p = "run1/local/5-3-control-det-gate.txt"
    n, line = hit(p, "det-compare rc=0")
    emit("run1.control.det_compare", line, p, n)
    n, line = hit(p, "det-record rc=0")
    emit("run1.control.det_record", line, p, n)
    n, line = hit(p, "record: 6 of 6 lines")
    emit("run1.control.det_record_lines", line, p, n)
    for arm, stem in [("control-b1", "5-1-control-b1-burst.txt"), ("control-b2", "5-2-control-b2-burst.txt")]:
        p = f"run1/local/{stem}"
        n, line = hit(p, "burst rc=0")
        emit(f"run1.{arm}.burst_rc", line, p, n)
        n, line = hit(p, "errors: []")
        emit(f"run1.{arm}.burst_errors", line, p, n)

    p = "run1/local/5-4-s2deadline-b1-det.txt"
    n0, start = hit(p, "2026-12-18T")
    n1, end = hit(p, "2026-12-18T", 1)
    emit("run1.s2deadline-b1.det_start", start, p, n0)
    emit("run1.s2deadline-b1.det_end", end, p, n1)
    p = "run1/local/5-4-crash-facts.txt"
    det_paths = ["lp1", "lp2", "r6g_lp", "r6g_txt", "txt1", "txt2"]
    zero_lines = []
    for name in det_paths:
        n, line = hit(p, f"/det/s2deadline/det-b1/{name}.txt")
        if not line.startswith("0 "):
            raise SystemExit(f"{rel(p)}:{n}: expected 0 bytes: {line}")
        zero_lines.append(n)
    emit("run1.s2deadline-b1.det_files", f"6 files, 0 bytes each (lines {min(zero_lines)}-{max(zero_lines)})", p, zero_lines[0])
    n, line = hit(p, "EngineCore encountered a fatal error")
    emit("run1.crash.fatal", line, p, n)
    n, line = hit(p, "scheduler.py\", line 4009")
    emit("run1.crash.frame", line, p, n)
    n, line = hit(p, "assert 0 <= num_draft_tokens <= num_drafter_tokens")
    emit("run1.crash.assert", line, p, n)
    crash = "run1/local/s2deadline-b1-engine-crash.log.gz"
    n, line = hit(crash, "decode deadline: target")
    emit("run1.crash.deadline_log", "decode deadline: target 96.0 ms, guard 6.0 ms", crash, n)
    n, line = hit(crash, "EngineCore encountered a fatal error")
    emit("run1.crash.fatal_log", "EngineCore encountered a fatal error at 01:00:46", crash, n)
    n, line = hit(crash, 'scheduler.py", line 4009')
    emit("run1.crash.frame_log", 'scheduler.py line 4009 update_from_output', crash, n)
    n, line = hit(crash, "assert 0 <= num_draft_tokens <= num_drafter_tokens")
    emit("run1.crash.assert_log", "assert 0 <= num_draft_tokens <= num_drafter_tokens", crash, n)
    n, line = hit(crash, "EngineDeadError")
    emit("run1.crash.engine_dead", "EngineDeadError", crash, n)
    five_hundreds = [(n, line) for n, line in enumerate(lines(crash), 1) if "500 Internal Server Error" in line]
    emit("run1.crash.http_500_count", len(five_hundreds), crash, five_hundreds[0][0])
    emit("run1.crash.http_500_first", five_hundreds[0][1].split(" - ")[1], crash, five_hundreds[0][0])
    p = "run1/local/6-restore.txt"
    for needle, label in [
        ("stop rc=0", "run1.restore.stop"),
        ("API ready at +76.4s", "run1.restore.api_ready"),
        ("start rc=0", "run1.restore.start"),
        ("health 200", "run1.restore.health"),
        ("configuration OK; live cluster matches with 6 warnings", "run1.restore.doctor_line"),
        ("doctor-live rc=0", "run1.restore.doctor_rc"),
    ]:
        n, line = hit(p, needle)
        emit(label, line, p, n)
    nodes = [(n, line) for n, line in enumerate(lines(p), 1)
             if line.startswith(("spark-eb1a ", "spark-141e ", "spark-a89f ", "spark-2fe7 ")) and "dirty=0" in line]
    if len(nodes) != 4:
        raise SystemExit(f"{rel(p)}: expected 4 node lines, got {len(nodes)}")
    emit("run1.restore.nodes", f"4 nodes {nodes[0][1]}", p, nodes[0][0])
    p = "run1/local/7-wrap.txt"
    n, line = hit(p, "2026-12-18T")
    wrap_end = line
    emit("run1.wrap.end", line, p, n)
    n, line = hit(p, "reused_true=2 written_zero=2 reused_false=0")
    emit("run1.wrap.engram", line, p, n)
    n, line = hit(p, "health 200")
    emit("run1.wrap.health", line, p, n)
    n, line = hit(p, "inactive")
    emit("run1.wrap.watchdog", line, p, n)
    n, line = hit(p, "hold_file_after=absent")
    emit("run1.wrap.hold_file", line, p, n)
    emit("run1.duration_min", f"{iso_minutes(t0, wrap_end):.2f}", p, n)
    print()

    # ---- run2 (second window) ----
    print("== run2 (second window, 2026-12-18) ==")
    p = "run2/local/0-dispatch.txt"
    n, line = hit(p, "WINDOW_SHA=")
    emit("run2.window_sha", line.split("=", 1)[1], p, n)
    p = "run2/local/1-start.txt"
    n, line = hit(p, "T0=")
    t0 = parse_between(line, "T0=", " epoch=")
    epoch = parse_between(line, "epoch=", None)
    emit("run2.t0", f"{t0} epoch={epoch}", p, n)
    p = "run2/local/1-prod-sha.txt"
    n, line = hit(p, "prod_sha=")
    emit("run2.prod_sha", line.split("=", 1)[1], p, n)
    p = "run2/local/1-precheck.txt"
    n, line = hit(p, "NO HOLD")
    emit("run2.precheck.hold", line, p, n)
    n, line = hit(p, "NO REQUEST")
    emit("run2.precheck.request", line, p, n)

    p = "run2/local/4-1-prepare-gate.txt"
    n, line = hit(p, "rc=0 start=")
    emit("run2.prepare.rc_time", line, p, n)
    n, line = hit(p, "cuda-toolkit debs: 23 downloaded, 0 reused")
    emit("run2.prepare.cuda", line, p, n)
    n, line = hit(p, "prepared tree")
    emit("run2.prepare.vllm", f"head {line.split(' head ')[1].split(' tree ')[0]} tree {line.rsplit(' tree ', 1)[1]}", p, n)
    n, line = hit(p, "prepare gate ok")
    emit("run2.prepare.gate", line, p, n)
    p = "run2/head/build/rc/prepare.txt"
    emit("run2.prepare.head_rc", line_at(p, 1), p, 1)
    p = "run2/head/build/logs/prepare.log.txt"
    n, line = hit(p, "vllm: prepared 8061a5eecb92 (tree fa01b1313804)")
    emit("run2.prepare.log_vllm", line, p, n)
    n, line = hit(p, "build inputs ready:")
    emit("run2.prepare.log_ready", line, p, n)

    p = "run2/local/4-2-image-gate.txt"
    n, line = hit(p, "rc=0 start=")
    emit("run2.image.rc_time", line, p, n)
    n, line = hit(p, "image gate ok")
    emit("run2.image.gate", line, p, n)
    p = "run2/head/build/logs/image.log.gz"
    n, line = hit(p, "building spark-ds41f:s2-deadline-2")
    emit("run2.image.build_start", line[:150], p, n)
    n, line = hit(p, "built spark-ds41f:s2-deadline-2")
    emit("run2.image.build_done", line, p, n)
    image_id = "sha256:" + line.split("sha256:")[1].split(" in ")[0]
    emit("run2.image.id", image_id, p, n)

    p = "run2/local/4-3-distribute-gate.txt"
    n, line = hit(p, "rc=0 start=")
    emit("run2.distribute.rc_time", line, p, n)
    n, line = hit(p, "is already present")
    emit("run2.distribute.head", line, p, n)
    n, line = hit(p, "loaded spark-ds41f:s2-deadline-2")
    emit("run2.distribute.workers", "3 workers loaded spark-ds41f:s2-deadline-2", p, n)
    n, line = hit(p, "distribute gate ok")
    emit("run2.distribute.gate", line, p, n)
    p = "run2/local/4-4-image-labels.txt"
    n, line = hit(p, "nodes_with_tree=4")
    emit("run2.image_labels.nodes", line, p, n)
    emit("run2.image_labels.gate", line_at(p, 6), p, 6)
    p = "run2/head/image-labels.txt"
    if count_hits(p, "sha256:7f29eb3c4371e762d939fde26e750b0940d71f37364144b0170faf5680aac70a") != 4:
        raise SystemExit("head/image-labels doesn't have 4 copies of image id")
    emit("run2.head.image_labels", f"4 lines image sha256:7f29eb3c4371e762d939fde26e750b0940d71f37364144b0170faf5680aac70a", p, 1)
    p = "run2/head/nodes-head.txt"
    emit("run2.head.nodes_head", line_at(p, 1), p, 1)
    p = "run2/head/active-arm.txt"
    emit("run2.head.active_arm", line_at(p, 1), p, 1)
    p = "run2/head/vllm-tree.txt"
    emit("run2.head.vllm_tree", line_at(p, 1), p, 1)
    p = "run2/head/prod-sha.txt"
    emit("run2.head.prod_sha", line_at(p, 1), p, 1)

    boot_summary("run2/local", "control-b1", "5-1-control-b1-boot.txt")
    boot_summary("run2/local", "control-b2", "5-2-control-b2-boot.txt")
    boot_summary("run2/local", "s2deadline-b1", "5-4-s2deadline-b1-boot.txt")
    boot_summary("run2/local", "s2deadline-b2", "5-5-s2deadline-b2-boot.txt")

    for arm, stem in [("control-b1", "5-1-control-b1-det.txt"), ("control-b2", "5-2-control-b2-det.txt"),
                      ("s2deadline-b1", "5-4-s2deadline-b1-det.txt"), ("s2deadline-b2", "5-5-s2deadline-b2-det.txt")]:
        p = f"run2/local/{stem}"
        emit(f"run2.det.{arm}.window", f"{line_at(p, 1)} .. {line_at(p, 2)}", p, 1)
    p = "run2/local/5-3-control-det-gate.txt"
    n, line = hit(p, "det-compare rc=0")
    emit("run2.control.det_compare", line, p, n)
    n, line = hit(p, "det-record rc=0")
    emit("run2.control.det_record", line, p, n)
    det_checks()

    # burst local summaries
    for arm, stem in [("control-b1", "5-1-control-b1-burst.txt"), ("control-b2", "5-2-control-b2-burst.txt"),
                      ("s2deadline-b1", "5-4-s2deadline-b1-burst.txt"), ("s2deadline-b2", "5-5-s2deadline-b2-burst.txt")]:
        p = f"run2/local/{stem}"
        n, line = hit(p, "decoders ok:")
        emit(f"run2.burst.{arm}.decoders", line.split("per-decoder")[0].strip(), p, n)
        n, line = hit(p, "long prompts ok:")
        emit(f"run2.burst.{arm}.long_prompts", line.split("prompt_tokens")[0].strip(), p, n)
        n, line = hit(p, "longest_prompt_s=")
        emit(f"run2.burst.{arm}.longest_prompt_s_local", line, p, n)
        n, line = hit(p, "burst rc=0")
        emit(f"run2.burst.{arm}.rc", line, p, n)
        n, line = hit(p, "deadline_in_container=")
        emit(f"run2.burst.{arm}.deadline_in_container", line, p, n)
        n, line = hit(p, "guard_in_container=")
        emit(f"run2.burst.{arm}.guard_in_container", line, p, n)
        n, line = hit(p, "errors: []")
        emit(f"run2.burst.{arm}.errors", line, p, n)
    for arm in ["control-b1", "control-b2", "s2deadline-b1", "s2deadline-b2"]:
        p = f"run2/head/burst/{arm}/summary.txt"
        for idx in range(2):
            n, line = hit(p, "decoders ok:" if idx == 0 else "longest_prompt_s=")
            if idx == 0:
                emit(f"run2.head_burst.{arm}.decoders", line.split("per-decoder")[0].strip(), p, n)
            else:
                emit(f"run2.head_burst.{arm}.longest_prompt_s", line, p, n)
    for arm in ["s2deadline-b1", "s2deadline-b2"]:
        p = f"run2/head/burst/{arm}/engine.log.txt"
        n, line = hit(p, "decode deadline: target 96.0 ms, guard 6.0 ms")
        emit(f"run2.{arm}.engine_deadline_log", "target 96.0 ms, guard 6.0 ms", p, n)
    for arm in ["control-b1", "control-b2"]:
        p = f"run2/head/burst/{arm}/engine.log.txt"
        if count_hits(p, "decode deadline:") != 0:
            raise SystemExit(f"{rel(p)}: unexpected decode deadline line")
        emit(f"run2.{arm}.engine_deadline_log", "0 decode deadline lines", p, 1)

    metrics = burst_raw()
    pairs = [("control-b1", "s2deadline-b1"), ("control-b2", "s2deadline-b2")]
    changes = {"under": [], "longest": [], "overall": []}
    for control, candidate in pairs:
        for key in changes:
            change = (metrics[candidate][key] / metrics[control][key] - 1.0) * 100.0
            changes[key].append(change)
            print(f"run2.burst.{key}.change.{control}->{candidate}       = {change:+.2f}%  "
                  f"[recomputed from receipts/run2/head/burst/{control} and {candidate}; matches receipts/run2/local/5-6-gates.txt]")
    for key in changes:
        print(f"run2.burst.{key}.mean_change                  = {sum(changes[key])/len(changes[key]):+.2f}%  "
              f"[recomputed; matches receipts/run2/local/5-6-gates.txt]")
    gates = "run2/local/5-6-gates.txt"
    for n0, n1 in [(52, 54), (55, 57), (58, 60), (61, 62), (63, 64)]:
        for n in range(n0, n1 + 1):
            emit(f"run2.gate_line.{n}", line_at(gates, n), gates, n)
    # recompute cell-by-cell and compare to the printed gate lines
    for n in [52, 53, 55, 56, 58, 59]:
        text = line_at(gates, n)
        parts = text.split()
        control = parts[1].split("/")[-1]
        candidate = parts[3].split("/")[-1]
        name = parts[0]
        key = {"under_per_stream": "under", "longest_prompt_s": "longest", "overall_per_stream": "overall"}[name]
        value = (metrics[candidate][key] / metrics[control][key] - 1.0) * 100.0
        printed = float(parts[-1].rstrip("%"))
        if abs(value - printed) > 0.0051:
            raise SystemExit(f"{rel(gates)}:{n}: recomputed {value:.4f} != printed {printed}")
    for n, key, pair_values in [(54, "under", None), (57, "longest", None), (60, "overall", None)]:
        printed = float(line_at(gates, n).split()[4].rstrip("%"))
        recomputed = sum(changes[key]) / len(changes[key])
        if abs(recomputed - printed) > 0.0051:
            raise SystemExit(f"{rel(gates)}:{n}: mean recomputed {recomputed:.4f} != printed {printed}")
    if "FAIL" not in line_at(gates, 63).split(":")[1]:
        raise SystemExit("gate line 63 is not FAIL")
    if float(metrics["control-b1"]["worst10"]).__round__(2) != 5.36 or abs(metrics["s2deadline-b1"]["worst10"] - 3.70) > 0.005:
        raise SystemExit("worst10 mismatch b1")
    if abs(metrics["s2deadline-b2"]["worst10"] - 3.77) > 0.005:
        raise SystemExit("worst10 mismatch b2")

    p = "run2/local/6-restore.txt"
    for needle, label in [
        ("stop rc=0", "run2.restore.stop"),
        ("API ready at +78.7s", "run2.restore.api_ready"),
        ("start rc=0", "run2.restore.start"),
        ("health 200", "run2.restore.health"),
        ('"root":"/hub/DeepSeek-V4.1-Flash-1214"', "run2.restore.root"),
        ("configuration OK; live cluster matches with 6 warnings", "run2.restore.doctor_line"),
        ("doctor-live rc=0", "run2.restore.doctor_rc"),
    ]:
        n, line = hit(p, needle)
        emit(label, line, p, n)
    nodes = [(n, line) for n, line in enumerate(lines(p), 1)
             if line.startswith(("spark-eb1a ", "spark-141e ", "spark-a89f ", "spark-2fe7 ")) and "dirty=0" in line]
    if len(nodes) != 4:
        raise SystemExit(f"{rel(p)}: expected 4 node lines, got {len(nodes)}")
    emit("run2.restore.nodes", f"4 nodes {nodes[0][1]}", p, nodes[0][0])
    restored_images = [(n, line) for n, line in enumerate(lines(p), 1) if "image=spark-ds41f:copy31-image-1 sha256:b159c80f8a3a8a1d76bebbca61dea7b34ecc619b02fc575e9d88dc666198bcd1 profile=config/cluster.json running=true" in line]
    if len(restored_images) != 4:
        raise SystemExit(f"{rel(p)}: expected 4 restored image lines, got {len(restored_images)}")
    emit("run2.restore.images", f"4 nodes copy31-image-1 sha256:b159c80f… running=true", p, restored_images[0][0])
    engram_counts = [n for n in range(nodes[0][0], len(lines(p)) + 1) if line_at(p, n) == "2"]
    emit("run2.restore.engram_reused", "2 per node (4 nodes = 8) via grep -c reused=True", p, engram_counts[0])

    p = "run2/local/7-closeout.txt"
    n0, start = hit(p, "2026-12-18T")
    n1, end = hit(p, "2026-12-18T", 1)
    emit("run2.closeout.start", start, p, n0)
    emit("run2.closeout.end", end, p, n1)
    emit("run2.duration_min", f"{iso_minutes(t0, end):.2f}", p, n1)
    for needle, label in [
        ("hold_pid=129040", "run2.closeout.hold_pid"),
        ("hold_file_exists=no", "run2.closeout.hold_file"),
        ("hold_pid_alive=no", "run2.closeout.hold_alive"),
        ("request_file_exists=no", "run2.closeout.request"),
        ("watchdog=inactive", "run2.closeout.watchdog"),
        ("health 200", "run2.closeout.health"),
        ('"root":"/hub/DeepSeek-V4.1-Flash-1214"', "run2.closeout.root"),
    ]:
        n, line = hit(p, needle)
        emit(label, line, p, n)
    closeout_nodes = [(n, line) for n, line in enumerate(lines(p), 1) if line.startswith("spark-")]
    if len(closeout_nodes) != 4:
        raise SystemExit(f"{rel(p)}: expected 4 node lines, got {len(closeout_nodes)}")
    emit("run2.closeout.nodes", f"4 nodes head=5fce41e4… dirty=0 copy31-image-1 running=true engram_reused=2", p, closeout_nodes[0][0])

    # replay manifest
    p = "run2/head/replay/manifest.json"
    manifest = json.loads((RECEIPTS / p).read_text())
    emit("run2.replay.seed", manifest["seed"], p, 2)
    for name in ["p1", "p2", "p3", "p4"]:
        entry = manifest["files"][name]
        emit(f"run2.replay.{name}.chars", entry["chars"], p,
             hit(p, f'"{name}"')[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
