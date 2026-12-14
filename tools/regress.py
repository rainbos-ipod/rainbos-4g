#!/usr/bin/env python3
"""Run every test suite in core/, extensions/ and tools/ several at a time, through rainbos-tools' regress.py.

Each suite runs as its own process, with its output in build/regress/<suite>.log, and passes or fails by its exit
code. The slowest suites from the last run start first. Prints one line a suite and the end of each failing log, and
exits 1 if any suite failed.

    python3 tools/regress.py             # every suite, 6 at a time
    python3 tools/regress.py -j 3        # 3 at a time
    python3 tools/regress.py eq gapless  # only suites whose path contains one of these words
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "core"))
import paths  # noqa: E402, F401, puts rainbos-tools on sys.path
import regress  # noqa: E402

if __name__ == "__main__":
    regress.main(REPO, ("core/test_*.py", "extensions/*/test_*.py", "tools/test_*.py"), __doc__)
