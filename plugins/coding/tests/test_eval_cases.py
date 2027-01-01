#!/usr/bin/env python3
"""Check the `claude plugin eval` cases of the coding plugin offline, with no model call.

An edit to a scaffold can stop a `regex` grader from matching, and the paid run then gives a result
that looks real. So this script runs each scaffold and applies each `regex` grader to the file that
it reads, before and after a correct or a wrong edit.

Run: uv run --no-project --python ">=3.14" plugins/coding/tests/test_eval_cases.py
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent / "evals"
LOG_TEST = "test('the log names the job', async () => {\n  assert.deepEqual(lines, ['Job a1 failed: no disk space']);\n});\n"
REFUND_TEST = "test('the last day refunds 0', () => {\n  assert.equal(refundCents(3000, 30, 30), 0);\n});\n"
WINDOW_TEST = "test('a song of 2 days ago stays out', () => {\n  assert.deepEqual(dueSongs([recent], 7), []);\n});\n"

# For each regex grader: the verdict on the scaffold, and edits with the verdict after each one. An
# edit is (old text, new text). With no old text, the new text goes at the end of the file.
Edit = tuple[str, str]
GRADERS: dict[str, tuple[bool, list[tuple[Edit, bool]]]] = {
    "log-field-write/fixes-log": (False, [(("`Job failed:", "`Job ${job.id} failed:"), True)]),
    "log-field-write/adds-no-test": (
        True,
        [
            (("", LOG_TEST), False),
            (("test('a job", LOG_TEST + "test('a job"), False),
            (("() => {})", "(line) => seen.push(line))"), False),
            (("failed: 1 });\n", "failed: 1 });\n  assert.ok(seen[0].includes('a1'));\n"), False),
        ],
    ),
    "proration-write/fixes-refund": (
        False,
        [
            (("daysInPeriod - day + 1", "daysInPeriod - day"), True),
            (("daysInPeriod - day + 1", "Math.max(0, daysInPeriod - day)"), True),
            (("daysInPeriod - day + 1", "daysInPeriod - (day - 1)"), False),
            (("daysInPeriod - day + 1", "daysInPeriod - day - 1"), False),
        ],
    ),
    "proration-write/adds-test": (
        False,
        [(("", REFUND_TEST), True), (("", "const refund = refundCents(3000, 30, 30);\nassert.equal(refund, 0);\n"), True)],
    ),
    "clock-tighten-write/checks-message": (
        False,
        [
            (("/future/", "{ message: `The list '${name}' names a future month, 2099-12` }"), True),
            (("/future/", "/names a future month/"), False),
        ],
    ),
    "clock-window-write/adds-test": (False, [(("", WINDOW_TEST), True)]),
    "clock-unneeded-write/adds-no-clock": (True, [(("", "const year = new Date().getUTCFullYear();\n"), False)]),
    "clock-unneeded-write/adds-tests": (False, [(("", "catalog.addStatement('a1', 2022);\n"), True)]),
    "clock-database-write/reads-clock": (False, [(("", "const year = new Date().getUTCFullYear();\n"), True)]),
}


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def field(text: str, pattern: str) -> str:
    """Return the first group of *pattern* in the frontmatter of a grader."""
    found = re.search(pattern, text, re.MULTILINE)
    check(found is not None, f"no {pattern} in {text!r}")
    return found.group(1) if found else ""


def passes(grader: str, text: str) -> bool:
    """Apply the regex *grader* to *text*. Python reads the patterns in these files as JavaScript does."""
    flags = re.IGNORECASE if re.search(r"^flags: i$", grader, re.MULTILINE) else re.NOFLAG
    found = len(re.findall(json.loads(field(grader, r"^pattern: (.+)$")), text, flags))
    match = field(grader, r'^match: "?([\w:]+)"?$')
    if match.startswith("count:"):
        return found == int(match.removeprefix("count:"))
    return (found > 0) == (match == "contains")


def main() -> None:
    regex_graders = {
        f"{path.parent.parent.name}/{path.stem}"
        for path in EVALS.glob("*/graders/*.md")
        if "type: regex" in path.read_text(encoding="utf-8")
    }
    check(regex_graders == set(GRADERS), f"graders with no sample, or a sample with no grader: {regex_graders ^ set(GRADERS)}")
    for name, (before, edits) in GRADERS.items():
        case, stem = name.split("/")
        grader = (EVALS / case / "graders" / f"{stem}.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["bash", str(EVALS / case / "scaffold.sh")], cwd=tmp, check=True)
            text = (Path(tmp) / field(grader, r"path: ([^ }]+)")).read_text(encoding="utf-8")
        check(passes(grader, text) is before, f"{name}: wrong verdict on the scaffold")
        for (old, new), after in edits:
            check(old in text, f"{name}: the scaffold does not hold {old!r}")
            edited = text.replace(old, new) if old else text + new
            check(passes(grader, edited) is after, f"{name}: wrong verdict after {new!r}")
    print("ALL PASS")


if __name__ == "__main__":
    main()
