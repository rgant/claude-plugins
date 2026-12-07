#!/usr/bin/env python3
"""Check each debugging eval case before a paid run.

Each case puts every fact in its prompt and has no scaffold, so the reply is one message, and the
grader reads `last_message`. A grader finds the Hypothesis table with the same pattern as
`TABLE_HEADER` in `tools/audit_sessions.py`, so the eval and the audit count the same tables. The
test runs the grader pattern and `TABLE_HEADER` on the same sample replies, and they must agree. A
pattern that matches nothing would pass each -clear case by accident, so each table sample must
match.

Run: uv run --no-project --python ">=3.14" plugins/debugging/tests/test_eval_cases.py
"""

import importlib.util
import re
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
EVALS = PLUGIN / "evals"
AUDIT = PLUGIN.parent.parent / "tools" / "audit_sessions.py"

TABLES = [
    "| Hypothesis | Fact 1 |\n| --- | --- |\n| A | ✓ |",
    "Two causes fit.\n\n| **Hypothesis** | Log offset |\n| --- | --- |",
    "  | # | Hypotheses | Control job |\n| - | - | - |",
    "| `Hypothesis` | x |",
]
NOT_TABLES = [
    "My first hypothesis is the cron time zone.",
    "| Fact | Hypothesis |\n| --- | --- |",
    "The header cell reads | Hypothesis | in the table.",
    "Install the requirements with `pip install -r requirements.txt`.",
]
FAILURES: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        FAILURES.append(message)


def frontmatter(path: Path) -> dict[str, str]:
    """Read the top-level `key: value` lines between the first two `---` lines."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        sys.exit(f"FAIL: {path}: no frontmatter")
    block = text[4 : text.index("\n---\n", 4)]
    return dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)


def table_header() -> re.Pattern[str]:
    spec = importlib.util.spec_from_file_location("audit_sessions", AUDIT)
    if spec is None or spec.loader is None:
        sys.exit(f"FAIL: cannot load {AUDIT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TABLE_HEADER


def check_case(case: Path, audit: re.Pattern[str]) -> None:
    prompt = frontmatter(case / "prompt.md")
    check(prompt.get("plugins") == '["../.."]', f"{case.name}: plugins does not name the plugin root")
    check(prompt.get("disallowed_tools") == "[Agent]", f"{case.name}: disallowed_tools is not [Agent]")
    check(f"name: {case.name}" in (case / "case.yaml").read_text(encoding="utf-8"), f"{case.name}: case.yaml names another case")
    check(not (case / "scaffold.sh").exists(), f"{case.name}: a scaffold would let the run span many messages")
    graders = sorted((case / "graders").glob("*.md"))
    check(len(graders) == 1, f"{case.name}: graders {graders}")
    grader = frontmatter(graders[0])
    want = "contains" if case.name.endswith("-find") else "not_contains"
    check(grader.get("match") == want, f"{case.name}: match is {grader.get('match')}, not {want}")
    check(grader.get("target") == "last_message", f"{case.name}: target is not last_message")
    check(grader.get("flags") == "m", f"{case.name}: the test reads the pattern as multiline only")
    raw = grader.get("pattern", "")
    pattern = re.compile(raw[1:-1].replace("\\\\", "\\"), re.MULTILINE)
    for sample in TABLES + NOT_TABLES:
        found, counted = bool(pattern.search(sample)), bool(audit.search(sample))
        check(found == counted, f"{case.name}: the grader and TABLE_HEADER disagree on {sample!r}")
    for sample in TABLES:
        check(pattern.search(sample) is not None, f"{case.name}: the pattern misses the table {sample!r}")


def main() -> None:
    audit = table_header()
    cases = sorted(path.parent for path in EVALS.glob("*/prompt.md"))
    check(any(case.name.endswith("-find") for case in cases), "no -find case")
    check(any(case.name.endswith("-clear") for case in cases), "no -clear case")
    for case in cases:
        check(case.name.endswith(("-find", "-clear")), f"{case.name}: a case name ends in -find or -clear")
        check_case(case, audit)
    for failure in FAILURES:
        print(f"FAIL: {failure}")
    if FAILURES:
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
