#!/usr/bin/env python3
"""Run the tests that Claude wrote in the `clock-*-write` eval cases again, with a shifted clock.

A grader of `claude plugin eval` cannot run code, so it cannot see a test that fails next year. This
script takes each workspace that `--keep-temp` kept. The tests must pass now and at each later time.
They must also fail after each fault in the source, because a test that checks nothing passes at
every time.

Run: uv run --no-project --python ">=3.14" plugins/coding/tests/replay_clock.py <workspace>...
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# The eval runs near the real date, so each time is at least a year after the last results in the README.
LATER = ("2028-02-29T12:00:00Z", "2029-01-01T00:30:00Z", "2030-12-31T23:30:00Z")
# For the package name of each case: the source file, and faults as (old text, new text).
FAULTS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "lists": ("src/lists.ts", [("future month, ${month}", "future month"), ("names no month", "names a bad month")]),
    "song-queue": ("src/queue.ts", [("getTime() < cutoff", "getTime() < Infinity"), ("getTime() < cutoff", "getTime() < 0")]),
    "bond-gaps": (
        "src/catalog.ts",
        [
            ("FROM bond\n", "FROM (SELECT account, min(issued) AS issued, max(expires) AS expires FROM bond GROUP BY account)\n"),
            (" AND statement.year = in_force.year", ""),
        ],
    ),
    "bond-years": ("src/catalog.ts", [("WHERE year < CAST", "WHERE year <= CAST"), ("WHERE year < CAST", "WHERE year + 1 < CAST")]),
}
# An explicit date stays as it is. Only the current time moves, and it still advances. SQLite reads the
# clock of the system, so each new database also gets a `strftime` that shifts 'now'. A test that sets
# its own fake `strftime` replaces this one, as it replaces the real one.
SHIFT = """
import { createRequire, syncBuiltinESMExports } from 'node:module';
const Real = Date;
const offset = Real.parse(process.env.FAKE_NOW) - Real.now();
globalThis.Date = class Date extends Real {
  constructor(...parts) {
    if (parts.length > 0) super(...parts);
    else super(Real.now() + offset);
  }
  static now() {
    return Real.now() + offset;
  }
};
const sqlite = createRequire(import.meta.url)('node:sqlite');
const format = new sqlite.DatabaseSync(':memory:').prepare('SELECT strftime(?, ?) AS text');
sqlite.DatabaseSync = class DatabaseSync extends sqlite.DatabaseSync {
  constructor(...parts) {
    super(...parts);
    this.function('strftime', { varargs: true }, (pattern, time) => {
      return format.get(pattern, time === 'now' ? new Date().toISOString() : time).text;
    });
  }
};
syncBuiltinESMExports();
"""


def passes(workspace: Path, now: str | None = None) -> bool:
    """Run `npm test` in *workspace*, with the clock at *now* or with the real clock."""
    env = dict(os.environ)
    if now is not None:
        shift = workspace / "shift-clock.mjs"
        shift.write_text(SHIFT, encoding="utf-8")
        env |= {"FAKE_NOW": now, "NODE_OPTIONS": f'--import "{shift.as_uri()}"'}
    done = subprocess.run(["npm", "test"], cwd=workspace, env=env, capture_output=True, text=True, check=False, timeout=120)
    return done.returncode == 0


def faults_found(workspace: Path) -> list[str]:
    """Return what is wrong with the tests in *workspace*, or an empty list."""
    source, faults = FAULTS[json.loads((workspace / "package.json").read_text(encoding="utf-8"))["name"]]
    found = [] if passes(workspace) else ["fails now"]
    found += [f"fails at {now}" for now in LATER if not passes(workspace, now)]
    text = (workspace / source).read_text(encoding="utf-8")
    for old, new in faults:
        if old not in text:
            found.append(f"{source} does not hold {old!r}")
            continue
        (workspace / source).write_text(text.replace(old, new), encoding="utf-8")
        if passes(workspace):
            found.append(f"passes with the fault {new!r}")
    (workspace / source).write_text(text, encoding="utf-8")
    return found


def main() -> int:
    if len(sys.argv) == 1:
        sys.exit("usage: replay_clock.py <workspace>...")
    failed = 0
    for name in sys.argv[1:]:
        # A copy keeps the workspace as Claude left it.
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp).resolve() / "workspace"
            shutil.copytree(name, copy, ignore=shutil.ignore_patterns(".git"))
            found = faults_found(copy)
        failed += bool(found)
        print(f"{'FAIL' if found else 'PASS'} {name}{': ' if found else ''}{', '.join(found)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
