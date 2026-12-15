#!/usr/bin/env python3
"""Show that the tests of ``drop-engram-packed.py`` fail when one guard is removed.

Each mutation below deletes exactly one guard from the script (a protected tree, the
running-container refusal, the symbolic-link refusal, or the demand that the target
directory be exactly where it must be), writes the copy to a temporary directory and runs
``tests.test_ds1214_drop_engram_packed`` against it through ``DROP_ENGRAM_SCRIPT``. A
mutation survives when the suite still passes: that guard was not under test. The
unmutated script runs first through the same hook and must pass. Nothing mutated is left
in the repository; run from the repository root:

    python3 experiments/2026-12-15-ds1214-qualification/scripts/mutation_check.py
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = Path(__file__).resolve().parent / "drop-engram-packed.py"
TEST = "tests.test_ds1214_drop_engram_packed"
GUARD = "    os.path.join(\"nvmodels\", \"DeepSeek-V4.1-Flash-1017\"),\n"
MUTATIONS = (
    ("no-protection-1017", GUARD, "",
     ["test_protected_1017_weights_refuse"]),
    ("no-protection-1214", "    os.path.join(\"nvmodels\", \"DeepSeek-V4.1-Flash-1214\"),\n", "",
     ["test_protected_1214_weights_refuse"]),
    ("no-protection-dsv41-engram", "    \"dsv41-engram\",\n", "",
     ["test_protected_dsv41_engram_refuse", "test_protected_target_directory_refuses"]),
    ("no-running-container-refusal", "            problems.append(f\"{CONTAINER} is running\")\n", "            pass\n",
     ["test_running_container_refuses"]),
    ("no-running-labelled-container-refusal",
     "            problems.append(f\"containers with the label {PROFILE_LABEL} are still running: {', '.join(running)}\")\n",
     "            pass\n",
     ["test_other_running_labelled_container_refuses"]),
    ("no-symlink-refusal", "            problems.append(f\"not a regular file, a symbolic link: {path}\")\n", "            pass\n",
     ["test_symlink_refuses"]),
    ("no-exact-target", "    if target != expected:\n", "    if False:\n",
     ["test_protected_target_directory_refuses"]),
)


def run(script: Path) -> tuple[int, str, list[str]]:
    environment = dict(os.environ, DROP_ENGRAM_SCRIPT=str(script))
    result = subprocess.run([sys.executable, "-m", "unittest", TEST], cwd=ROOT, env=environment,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    failed = re.findall(r"^(?:FAIL|ERROR): (\S+)", result.stderr, re.M)
    return result.returncode, result.stderr, failed


def main() -> int:
    source = SCRIPT.read_text()
    print(f"script {SCRIPT.relative_to(ROOT)}")
    code, output, failed = run(SCRIPT)
    summary = re.findall(r"^Ran \d+ tests.*$|^OK.*$|^FAILED.*$", output, re.M)
    print(f"unmutated: rc={code} {'; '.join(summary)}")
    if code:
        return 1
    survived = 0
    with tempfile.TemporaryDirectory(prefix="ds1214-mutants-") as folder:
        for name, old, new, expected in MUTATIONS:
            if source.count(old) != 1:
                print(f"{name}: the guard text occurs {source.count(old)} times, not once: update MUTATIONS")
                survived += 1
                continue
            mutant = Path(folder) / f"{name}.py"
            mutant.write_text(source.replace(old, new))
            code, output, failed = run(mutant)
            missing = [test for test in expected if test not in failed]
            verdict = "killed" if code and not missing else "SURVIVED"
            survived += verdict == "SURVIVED"
            print(f"{name}: rc={code} {verdict}; failed: {', '.join(failed) or 'none'}")
            for line in output.splitlines():
                if line.startswith("AssertionError"):
                    print(f"    {line[:200]}")
    print("mutations surviving: %d of %d" % (survived, len(MUTATIONS)))
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
