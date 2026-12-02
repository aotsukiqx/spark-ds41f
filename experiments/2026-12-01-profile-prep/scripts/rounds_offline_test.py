#!/usr/bin/env python3
"""rounds.py end to end on a simulated head: no node, no engine, no Sonar, no clock.

usage: rounds_offline_test.py

Replaces everything rounds.py touches outside itself (the node readings, docker exec, the API, the
Sonar processes, time and the hold file) with fakes around one scripted scenario, runs one round
through main(), and checks the record: the warm-up and control ran unprofiled, /start_profile came
once the load decoded steadily and the warm-up was over, /stop_profile came when the profiled run
returned, the traces settled and moved into step-attr/<round>/ on both nodes, and the record and
rc.txt carry the control's and the profiled run's steps. Then the three guards: a node under the
memory floor stops before anything runs (rc 5), a node whose memory drops under the abort line while
profiling stops the profiler early, and cooling that never reaches the target stops (rc 4).
"""
import argparse
import json
import shutil
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rounds  # noqa: E402

RECORDED = Path(rounds.FALLBACK_PROMPTS) / "a-k1.json"
NODES = [("spark-eb1a", None), ("spark-w1", "192.168.2.20")]


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def monotonic(self) -> float:
        self.now += 1.0
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds

    def gmtime(self, *args):
        import time
        return time.gmtime(0)

    def strftime(self, fmt, value):
        return "00:00:00Z"


class Fake:
    """The world around rounds.py: nodes with memory, temperatures and a trace directory, an API
    with counters and a profiler, Sonar runs that write a recorded result."""

    def __init__(self, out: Path) -> None:
        self.out = out
        self.clock = Clock()
        self.mem = {node[0]: 18.5 for node in NODES}
        self.temps = {node[0]: 55 for node in NODES}
        self.temp_script: list[int] = []  # readings handed out in order before the steady value
        self.traces = {node[0]: {} for node in NODES}  # files in the trace directory
        self.subdirs = {node[0]: set() for node in NODES}
        self.posts: list[tuple[str, float]] = []
        self.sonar: list[tuple[str, str]] = []
        self.beats: list[str] = []
        self.listings = 0
        self.profile_on = False
        self.process_end: float | None = None
        self.polls = 0
        self.finished = False
        # Sonar's load: prompt tokens grow for the first four polls (prefill), then decode only.
        self.prompt, self.generation = 500.0, 1000.0

    # nodes
    def read_mem(self, node):
        return self.mem[node[0]]

    def read_temp(self, node):
        if self.temp_script:
            return self.temp_script.pop(0)
        return self.temps[node[0]]

    def docker_exec(self, node, script):
        name = node[0]
        directory = self.traces[name]
        if "mkdir -p" in script and "mv " not in script:
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if "stat -c" in script:
            self.listings += 1
            files = dict(directory)
            if self.profile_on or self.listings < 3:  # the ranks are still writing: sizes grow
                files = {file: size + self.listings * 100 for file, size in files.items()}
            return types.SimpleNamespace(returncode=0, stdout="".join(f"{file} {size}\n" for file, size in files.items()), stderr="")
        if "mv " in script:
            target = script.split("mkdir -p ")[1].split(" &&")[0].strip()
            self.subdirs[name].add(target)
            for file in list(directory):
                directory.pop(file)
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        if "ls " in script:
            target = script.split("ls /cache/profiles/step-attr/")[1].strip()
            files = [f"rank{index}.{target}.pt.trace.json.gz" for index in range(2)] if target in self.subdirs[name] else []
            return types.SimpleNamespace(returncode=0, stdout="\n".join(files) + "\n", stderr="")
        raise AssertionError(script)

    # API
    def metrics(self, base, timeout=10):
        self.polls += 1
        if self.polls > 4:
            self.generation += 40
        else:
            self.prompt += 3000
        return (f'vllm:num_requests_running{{engine_index="0"}} 16.0\n'
                f"vllm:generation_tokens_total{{engine_index=\"0\"}} {self.generation}\n"
                f"vllm:prompt_tokens_total{{engine_index=\"0\"}} {self.prompt}\n")

    def post(self, base, path, timeout=900):
        self.posts.append((path, self.clock.now))
        if path == "/start_profile":
            self.profile_on = True
            self.process_end = self.clock.now + 25
            return 200, ""
        for node in NODES:
            self.traces[node[0]][f"rank{NODES.index(node)}.1.pt.trace.json.gz"] = 1000
        self.profile_on = False
        return 200, ""

    # Sonar
    def run_sonar(self, command, log_path):
        output = Path(command[command.index("--output") + 1])
        label = command[command.index("--label") + 1]
        document = json.loads(RECORDED.read_text(encoding="utf-8"))
        document["label"] = label
        document["workload"]["duration_s"] = float(command[command.index("--duration") + 1])
        output.write_text(json.dumps(document), encoding="utf-8")
        log_path.write_text(f"sonar run {label}\n", encoding="utf-8")
        self.sonar.append((label, "control" if "control" in label else "warmup"))
        return 0

    def popen(self, command, stdout, stderr, stdin):
        output = Path(command[command.index("--output") + 1])
        label = command[command.index("--label") + 1]
        self.sonar.append((label, "profiled"))
        fake = self

        class Process:
            returncode = None

            def poll(self):
                if self.returncode is None and fake.process_end is not None and fake.clock.now >= fake.process_end:
                    document = json.loads(RECORDED.read_text(encoding="utf-8"))
                    document["label"] = label
                    document["workload"]["duration_s"] = 20.0
                    output.write_text(json.dumps(document), encoding="utf-8")
                    stdout.write("sonar run profiled\n")
                    self.returncode = 0
                    fake.finished = True
                return self.returncode

            def wait(self):
                return self.returncode

        return Process()

    def install(self):
        rounds.time = self.clock
        rounds.read_mem_gib = self.read_mem
        rounds.read_temp_c = self.read_temp
        rounds.in_container = self.docker_exec
        rounds.get_metrics = self.metrics
        rounds.post = self.post
        rounds.run_sonar = self.run_sonar
        rounds.beat = lambda current: self.beats.append(current)
        rounds.nodes_from_map = lambda: NODES
        rounds.subprocess = types.SimpleNamespace(Popen=self.popen, run=None, CompletedProcess=None,
                                                 DEVNULL=-3, STDOUT=-2)

        # the API probe at the start of main()
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def read(self):
                return json.dumps({"data": [{"id": "deepseek-v4.1-flash"}]}).encode()

        rounds.urllib.request.urlopen = lambda url, timeout=10: Response()
        return self


def check(condition, what: str) -> bool:
    print(f"  {'ok ' if condition else 'BAD'} {what}")
    return bool(condition)


def main() -> int:
    good = True
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "rt1201"
        fake = Fake(out).install()
        code = rounds.main(["--rounds", "c16-k1", "--out", str(out)])
        good &= check(code == 0, f"main rc {code}")
        record = json.loads((out / "rounds.json").read_text(encoding="utf-8"))["rounds"][0]
        good &= check([label for label, _ in fake.sonar] == ["c16-k1-warmup", "c16-k1-control", "c16-k1-profiled"],
                      f"Sonar runs in order: {[label for label, _ in fake.sonar]}")
        good &= check(record["control"]["rc"] == 0 and record["control"]["step_ms"] == 69.69 and record["control"]["failed"] == 0,
                      f"control rc {record['control']['rc']}, step {record['control']['step_ms']} ms")
        start = [at for path, at in fake.posts if path == "/start_profile"]
        stop = [at for path, at in fake.posts if path == "/stop_profile"]
        good &= check(len(start) == 1 and len(stop) == 1, f"/start_profile x{len(start)}, /stop_profile x{len(stop)}")
        profiled = record["profiled"]
        # steady after the fifth poll and three more (the seventh), the profiler 30 s after that.
        good &= check(profiled["steady_s"] == 13.0 and profiled["started_s"] == 43.0,
                      f"steady at {profiled.get('steady_s')} s, profiler started at {profiled.get('started_s')} s (steady + warm-up)")
        good &= check(fake.finished and stop[0] >= fake.process_end, f"profiler stopped at {stop} s after the run ended at {fake.process_end}")
        good &= check(profiled["rc"] == 0 and profiled["duration_s"] == 20 and profiled["step_ms"] == 69.69,
                      f"profiled rc {profiled['rc']}, window {profiled['duration_s']} s, step {profiled['step_ms']} ms")
        good &= check(profiled["min_mem_gib_while_profiling"] == 18.5, "memory watched while profiling")
        good &= check(all(sub == {"c16-k1"} for sub in fake.subdirs.values()) and all(not files for files in fake.traces.values()),
                      f"traces moved into step-attr/c16-k1/ on every node: {fake.subdirs}")
        good &= check(record["rank0_trace"] == "~/nvmodels/spark-ds41f/cache/profiles/step-attr/c16-k1/rank0.c16-k1.pt.trace.json.gz",
                      f"rank 0 trace {record['rank0_trace']}")
        good &= check(record["mem_before_gib"] == {"spark-eb1a": 18.5, "spark-w1": 18.5} and record["temps_after_c"] == {"spark-eb1a": 55, "spark-w1": 55},
                      "MemAvailable and temperatures of every node in the record")
        good &= check("c16-k1 cool_to=55C control rc=0 step=69.69ms profiled rc=0 step=69.69ms" in (out / "rc.txt").read_text()
                      and "done " in (out / "rc.txt").read_text(), "rc.txt lines")
        good &= check(fake.beats and "profile-prep: rounds done" in fake.beats, f"hold heartbeats {len(fake.beats)}")
        log_text = (out / "runs/c16-k1-profiled.log").read_text()
        good &= check(log_text == "sonar run profiled\n", f"the profiled run's log: {log_text!r}")
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "rt1201"
        fake = Fake(out).install()
        fake.mem["spark-w1"] = 5.0  # the memory floor: a node at 5 GiB never lets the round start
        code = rounds.main(["--rounds", "c16-k1", "--out", str(out), "--mem-wait", "0"])
        good &= check(code == 5 and not fake.sonar, f"memory floor: rc {code}, Sonar runs {fake.sonar}")
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "rt1201"
        fake = Fake(out).install()
        rounds.read_mem_gib = lambda node: 3.5 if fake.profile_on else 18.5  # the profiler's buffers grow
        code = rounds.main(["--rounds", "c16-k1", "--out", str(out), "--skip-warmup"])
        record = json.loads((out / "rounds.json").read_text(encoding="utf-8"))["rounds"][0]
        early = record["profiled"].get("stopped_early")
        good &= check(code == 0 and early and early["mem_gib"] == {"spark-eb1a": 3.5, "spark-w1": 3.5}
                      and record["profiled"]["stop_profile"]["early"] and len([p for p in fake.posts if p[0] == "/stop_profile"]) == 1,
                      f"early stop: rc {code}, {early}")
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "rt1201"
        fake = Fake(out).install()
        rounds.read_temp_c = lambda node: 70  # never cools
        code = rounds.main(["--rounds", "c16-k1", "--out", str(out), "--cool-timeout", "0"])
        good &= check(code == 4 and not fake.sonar, f"cooling timeout: rc {code}, Sonar runs {fake.sonar}")
    with tempfile.TemporaryDirectory() as directory:
        out = Path(directory) / "rt1201"
        fake = Fake(out).install()
        rounds.run_sonar = lambda command, log_path: 97  # Sonar itself fails
        code = rounds.main(["--rounds", "c16-k1,c16-k16", "--out", str(out)])
        kept = json.loads((out / "rounds.json").read_text(encoding="utf-8"))["rounds"]
        good &= check(code == 7 and len(kept) == 1 and kept[0]["warmup"]["rc"] == 97 and kept[0]["state"] == {"control": "pending", "profiled": "pending"},
                      f"Sonar failure stops the rounds and keeps the round's record: rc {code}, warm-up rc {kept[0]['warmup']['rc'] if kept else None}")
    print("  " + ("PASS" if good else "FAIL"))
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
