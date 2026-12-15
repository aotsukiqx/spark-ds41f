#!/usr/bin/env python3
"""Delete one node's stale Engram packed rows before a start from other weights.

The reader (``vllm/models/deepseek_v4_1/common/engram.py``, ``open_disk_rows``) reuses a
packed file that exists with the expected number of bytes, whatever weights produced it,
and never looks at the weights' version. A start of the 1214 weights over the 1017 files
would serve 1017's tables beside 1214's weights without one error line, so the files go
before every such start: once before the first 1214 start (1017's files) and once before
production 1017 returns (1214's files). A start that finds no file repacks and logs
``Engram packed rows ... reused=False written_bytes=<n>``.

The files and their directory belong to root, so the window worker runs this on each node as
``sudo -n python3 <checkout>/experiments/2026-12-15-ds1214-qualification/scripts/drop-engram-packed.py --apply``.
The home directory comes from ``SUDO_USER``'s passwd entry, else from ``--home``; without
either the script refuses, and it never uses root's own home.

With ``--apply`` the script first proves the engine is stopped (no running container that
carries the profile label ``spark.cluster-config``), then removes only regular files named
``engram-layer{1,14}-tp4-rank<R>.packed`` directly inside
``<home>/nvmodels/spark-ds41f/cache/spark-ds41f/engram-264-v1``, whose real path must be
exactly that directory, and refuses any path whose real path lies under the 1017 weights,
the 1214 weights or ``~/dsv41-engram``. Each file's size and the first 16 hex digits of its
sha256 are printed before it is removed. Without ``--apply`` it lists and deletes nothing.

Exit status: 0 done (or nothing to do), 1 an error, 2 refused, 3 a ``*.packed`` file
remains after the removal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pwd
import re
import shutil
import socket
import stat
import subprocess
import sys

CONTAINER = "spark-ds41f"
PROFILE_LABEL = "spark.cluster-config"
RELATIVE = os.path.join("nvmodels", "spark-ds41f", "cache", "spark-ds41f", "engram-264-v1")
PROTECTED = (
    os.path.join("nvmodels", "DeepSeek-V4.1-Flash-1017"),
    os.path.join("nvmodels", "DeepSeek-V4.1-Flash-1214"),
    "dsv41-engram",
)
NAME = re.compile(r"engram-layer(?:1|14)-tp4-rank\d+\.packed\Z")
HASH_CHUNK = 8 << 20
EXIT_OK, EXIT_ERROR, EXIT_REFUSED, EXIT_LEFTOVER = 0, 1, 2, 3


def say(message: str) -> None:
    print(f"drop-engram-packed: {message}", flush=True)


def complain(message: str) -> None:
    print(f"drop-engram-packed: REFUSED: {message}", file=sys.stderr, flush=True)


def real(path: str) -> str:
    """The path with every symbolic link resolved; a path that does not exist is normalised."""
    return os.path.realpath(path)


def under(path: str, root: str) -> bool:
    return path == root or path.startswith(root + os.sep)


def home_directory(explicit: str | None) -> tuple[str | None, str | None]:
    """The user's home directory: ``--home``, else ``SUDO_USER``'s passwd entry. Never ``$HOME``."""
    if explicit:
        return real(os.path.abspath(os.path.expanduser(explicit))), None
    user = os.environ.get("SUDO_USER")
    if not user:
        return None, "no home directory: SUDO_USER is not set and --home was not given"
    try:
        return real(pwd.getpwnam(user).pw_dir), None
    except KeyError:
        return None, f"no home directory: SUDO_USER {user!r} has no passwd entry and --home was not given"


def docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)


def engine_problems() -> list[str]:
    """Why the engine cannot be proven stopped; empty when it is."""
    if shutil.which("docker") is None:
        return ["cannot prove the engine is stopped: no docker on PATH"]
    problems = []
    inspect = docker("inspect", CONTAINER)
    if inspect.returncode == 0:
        try:
            running = bool(json.loads(inspect.stdout)[0]["State"]["Running"])
        except (ValueError, KeyError, IndexError, TypeError) as error:
            return [f"cannot prove the engine is stopped: unreadable docker inspect {CONTAINER}: {error}"]
        say(f"{CONTAINER} container: {'running' if running else 'present and stopped'}")
        if running:
            problems.append(f"{CONTAINER} is running")
    elif "no such" in f"{inspect.stdout}{inspect.stderr}".lower():
        say(f"{CONTAINER} container: absent")
    else:
        detail = (inspect.stderr.strip() or inspect.stdout.strip())[:300]
        problems.append(f"cannot prove the engine is stopped: docker inspect {CONTAINER} failed: {detail}")
    listed = docker("ps", "--filter", f"label={PROFILE_LABEL}", "--format", "{{.Names}}")
    if listed.returncode:
        problems.append("cannot prove the engine is stopped: docker ps failed: "
                        + (listed.stderr.strip() or listed.stdout.strip())[:300])
    else:
        running = [line.strip() for line in listed.stdout.splitlines() if line.strip()]
        if running:
            problems.append(f"containers with the label {PROFILE_LABEL} are still running: {', '.join(running)}")
    return problems


def sha256_prefix(path: str, digits: int = 16) -> str:
    digest = hashlib.sha256()
    with open(path, "rb", buffering=0) as handle:
        while chunk := handle.read(HASH_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()[:digits]


def survey(target: str) -> tuple[list[str], list[str], list[str]]:
    """The directory's entries: the files this script removes, other ``*.packed``, ``*.tmp.*``."""
    remove, other_packed, temporary = [], [], []
    for name in sorted(os.listdir(target)):
        path = os.path.join(target, name)
        if NAME.fullmatch(name):
            remove.append(path)
        elif name.endswith(".packed"):
            other_packed.append(path)
        if ".tmp." in name:
            temporary.append(path)
    return remove, other_packed, temporary


def path_problems(target: str, expected: str, candidates: list[str], home: str) -> list[str]:
    """Every reason nothing may be removed: a directory that resolves elsewhere, a file that is
    not a regular file, and, judged on its own for each of the three, a real path under a
    protected tree."""
    problems = []
    if target != expected:
        problems.append(f"the target directory resolves elsewhere: {expected} -> {target}")
    for relative in PROTECTED:
        root = real(os.path.join(home, relative))
        if under(target, root):
            problems.append(f"protected {root}: the target directory lies under it ({target})")
        for path in candidates:
            resolved = real(path)
            if under(resolved, root):
                problems.append(f"protected {root}: {path} resolves to {resolved}")
    for path in candidates:
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            problems.append(f"not a regular file, a symbolic link: {path}")
        elif not stat.S_ISREG(info.st_mode):
            problems.append(f"not a regular file: {path}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="remove the files; without it, list them")
    parser.add_argument("--home", help="the user's home directory (default: SUDO_USER's passwd entry)")
    args = parser.parse_args(argv)

    say(f"node={socket.gethostname()} uid={os.geteuid()} mode={'apply' if args.apply else 'list'}")
    home, problem = home_directory(args.home)
    if problem:
        complain(problem)
        return EXIT_REFUSED
    if home == real(pwd.getpwuid(0).pw_dir):
        complain(f"{home} is root's own home directory, not the serving user's")
        return EXIT_REFUSED
    expected = os.path.join(home, RELATIVE)
    say(f"home={home}")
    say(f"target={expected}")

    if args.apply:
        problems = engine_problems()
        for problem in problems:
            complain(problem)
        if problems:
            return EXIT_REFUSED

    if not os.path.lexists(expected):
        say(f"target absent: nothing to {'remove' if args.apply else 'list'}")
        return EXIT_OK
    target = real(expected)
    if not os.path.isdir(target):
        complain(f"the target is not a directory: {expected}")
        return EXIT_REFUSED
    try:
        candidates, other_packed, temporary = survey(target)
    except OSError as error:
        complain(f"cannot list {target}: {error}")
        return EXIT_ERROR

    problems = path_problems(target, expected, candidates, home)
    for problem in problems:
        complain(problem)
    if problems:
        return EXIT_REFUSED
    if args.apply and not os.access(target, os.W_OK | os.X_OK):
        complain(f"no write access to {target}; run with sudo -n")
        return EXIT_REFUSED

    for path in candidates:
        try:
            info = os.stat(path)
            prefix = sha256_prefix(path)
        except OSError as error:
            complain(f"cannot read {path}: {error}")
            return EXIT_ERROR
        say(f"packed {os.path.basename(path)} bytes={info.st_size} sha256={prefix} mtime={int(info.st_mtime)}")
    say(f"candidates={len(candidates)} (two per node are expected)")

    if not args.apply:
        for path in other_packed:
            say(f"note: a *.packed file this script never removes is present: {path}")
        for path in temporary:
            say(f"note: a temporary leftover is present, left alone: {path}")
        say("list only: nothing removed")
        return EXIT_OK

    for path in candidates:
        os.unlink(path)
        say(f"removed {os.path.basename(path)}")
    try:
        remaining, other_packed, temporary = survey(target)
    except OSError as error:
        complain(f"cannot list {target} after the removal: {error}")
        return EXIT_ERROR
    for path in temporary:
        say(f"note: a temporary leftover is present, left alone: {path}")
    if remaining or other_packed:
        for path in remaining + other_packed:
            complain(f"a *.packed file remains: {path}")
        return EXIT_LEFTOVER
    say("directory holds no *.packed file")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
