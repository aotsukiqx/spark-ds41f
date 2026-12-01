#!/usr/bin/env python3
"""context_step_run.py OUT LABEL DEFS : Sonar's suite client on the one-step context suite, with the deployment's
Sonar environment (spark_ds41f.sonar.environment), from the head's checkout; the process's exit code is Sonar's."""
import os, subprocess, sys
sys.path.insert(0, os.getcwd())
from spark_ds41f import sonar  # noqa: E402
out, label, defs = sys.argv[1:4]
sys.exit(subprocess.run([sys.executable, "-m", "sonar", "suite", "http://192.168.2.23:8000", "--suite", f"{defs}/context-131k.json",
                         "--out", out, "--label", label, "--metadata", f"{defs}/metadata-{label}.json"],
                        env=sonar.environment(), cwd=os.getcwd(), stdin=subprocess.DEVNULL).returncode)
