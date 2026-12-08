#!/usr/bin/env python3
"""Run every test suite in core/, extensions/ and tools/ several at a time.

The extensions repository's regress.py runs its own suites through this one, with its own root and logs.

Each suite runs as its own process, with its output in build/regress/<suite>.log, and passes or fails by its exit
code. The slowest suites from the last run start first. Prints one line a suite and the end of each failing log, and
exits 1 if any suite failed.

    python3 tools/regress.py             # every suite, 6 at a time
    python3 tools/regress.py -j 3        # 3 at a time
    python3 tools/regress.py eq gapless  # only suites whose path contains one of these words
"""
import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PATTERNS = ("core/test_*.py", "extensions/*/test_*.py", "tools/test_*.py")
LOGS = REPO / "build/regress"


def suites(filters):
    found = [p for pattern in PATTERNS for p in sorted(REPO.glob(pattern))]
    names = [str(p.relative_to(REPO)) for p in found]
    return [n for n in names if not filters or any(f in n for f in filters)]


def log_name(suite):
    return suite.replace("/", "__").removesuffix(".py") + ".log"


def run(suite):
    start = time.monotonic()
    with open(LOGS / log_name(suite), "w") as log:
        code = subprocess.run([sys.executable, suite], cwd=REPO, stdout=log, stderr=subprocess.STDOUT).returncode
    return suite, code, time.monotonic() - start


def summary(suite):
    lines = (LOGS / log_name(suite)).read_text(errors="replace").splitlines()
    ran = next((l for l in reversed(lines) if l.startswith("Ran ")), "")
    result = next((l for l in reversed(lines) if l.startswith(("OK", "FAILED"))), "")
    return " ".join(x for x in (ran.split(" in ")[0], result) if x)


def main(root=None, patterns=None, doc=__doc__):
    """Runs the suites under root that match patterns, by default this repository's; doc is the help's text."""
    global REPO, PATTERNS, LOGS
    if root is not None:
        REPO, PATTERNS, LOGS = root, patterns, root / "build/regress"
    times_file = LOGS / "times.json"
    parser = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-j", "--jobs", type=int, default=6, help="suites at a time (default 6)")
    parser.add_argument("--tail", type=int, default=40, help="lines of each failing log to print (default 40)")
    parser.add_argument("filters", nargs="*", help="only suites whose path contains one of these")
    args = parser.parse_args()

    LOGS.mkdir(parents=True, exist_ok=True)
    times = json.loads(times_file.read_text()) if times_file.exists() else {}
    todo = sorted(suites(args.filters), key=lambda s: -times.get(s, 1e9))
    if not todo:
        sys.exit("no suites match")

    print(f"{len(todo)} suites, {args.jobs} at a time; logs in {LOGS.relative_to(REPO)}/", flush=True)
    start = time.monotonic()
    failed = []
    with ThreadPoolExecutor(args.jobs) as pool:
        for job in as_completed(pool.submit(run, s) for s in todo):
            suite, code, took = job.result()
            times[suite] = round(took, 1)
            status = "ok  " if code == 0 else "FAIL"
            print(f"{status} {took:6.0f}s  {suite}  {summary(suite)}", flush=True)
            if code:
                failed.append(suite)
    times_file.write_text(json.dumps(times, indent=1, sort_keys=True) + "\n")

    for suite in failed:
        lines = (LOGS / log_name(suite)).read_text(errors="replace").splitlines()
        print(f"\n--- {suite}, last {args.tail} lines ---")
        print("\n".join(lines[-args.tail:]))

    total = time.monotonic() - start
    print(f"\n{len(todo) - len(failed)} passed, {len(failed)} failed, in {total:.0f}s")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
