#!/usr/bin/env python3
"""Check the `claude plugin eval` cases of the reviews plugin offline, with no model call.

Each case needs the files that `claude plugin eval` loads. Its scaffold must run, and the diff in
`prompt.md` must describe the files that the scaffold writes, because the reviewer reads both.
The git-ignored private cases are checked too, when they exist.

Run: uv run --no-project --python ">=3.14" plugins/reviews/tests/test_eval_cases.py
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent / "evals"


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def frontmatter(path: Path) -> dict[str, str]:
    """Read the top-level `key: value` lines between the first two `---` lines."""
    text = path.read_text(encoding="utf-8")
    check(text.startswith("---\n"), f"{path}: no frontmatter")
    block = text[4 : text.index("\n---\n", 4)]
    return dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)


def regex_pattern(grader: Path) -> str:
    """Read the YAML double-quoted pattern, whose only escape in these files is a doubled backslash."""
    raw = frontmatter(grader)["pattern"]
    check(raw.startswith('"') and raw.endswith('"'), f"{grader}: pattern is not a quoted string")
    return raw[1:-1].replace("\\\\", "\\")


def check_diff(case: Path, workspace: Path) -> None:
    """Each file the diff adds or changes exists after the scaffold, and holds each added line."""
    body = (case / "prompt.md").read_text(encoding="utf-8")
    current: Path | None = None
    targets = 0
    for line in body.splitlines():
        if line.startswith("+++ "):
            name = line[4:]
            current = None if name == "/dev/null" else workspace / name.removeprefix("b/")
            if current is not None:
                targets += 1
                check(current.is_file(), f"{case.name}: the diff names {name}, and the scaffold does not write it")
        elif line.startswith("+") and current is not None:
            check(line[1:] in current.read_text(encoding="utf-8"), f"{case.name}: {current.name} lacks the added line {line[1:]!r}")
    check(targets > 0, f"{case.name}: the diff changes no file")


def main() -> None:
    cases = sorted(path.parent for path in EVALS.rglob("prompt.md") if "results" not in path.parts)
    check(any(case.name.endswith("-find") for case in cases), f"no find case under {EVALS}")
    for case in cases:
        meta = frontmatter(case / "prompt.md")
        check(meta.get("allowed_tools") == "[Read, Glob, Grep]", f"{case.name}: the reviewer must read and search only")
        check((case / "case.yaml").read_text(encoding="utf-8").count(f"name: {case.name}\n") == 1, f"{case.name}: case.yaml name")
        graders = sorted((case / "graders").glob("*.md"))
        check(len(graders) == 1, f"{case.name}: graders {graders}")
        grader = frontmatter(graders[0])
        check(grader["type"] == "regex" and grader["target"] == "last_message", f"{case.name}: grader type or target")
        expected_match = "not_contains" if case.name.endswith("-clear") else "contains"
        check(grader["match"] == expected_match, f"{case.name}: match is {grader['match']}")
        re.compile(regex_pattern(graders[0]))

        with tempfile.TemporaryDirectory() as tmp:
            env = {"PATH": os.environ["PATH"], "HOME": tmp}
            done = subprocess.run(["bash", str(case / "scaffold.sh")], cwd=tmp, env=env, capture_output=True, text=True, check=False)
            check(done.returncode == 0, f"{case.name}: scaffold exits {done.returncode}: {done.stderr}")
            check_diff(case, Path(tmp))
    print("ALL PASS")


if __name__ == "__main__":
    main()
