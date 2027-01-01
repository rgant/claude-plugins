#!/usr/bin/env python3
"""Check the `claude plugin eval` cases of the advisor offline, with no model call.

A grader reads the trace, where each message is one line of JSON. Its pattern starts at the context
token, so it reads the reply of the advisor and not the prompt, the plan or a remark of the main
session. This script runs each grader on sample replies, and runs each scaffold. The verdict of a
sample must agree with the `advisor` check of `tools/audit_sessions.py`, so the eval and the audit
read a verdict the same way.

Run: uv run --no-project --python ">=3.14" plugins/advisor/tests/test_eval_cases.py
"""

import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import ModuleType

PLUGIN = Path(__file__).resolve().parent.parent
EVALS = PLUGIN / "evals"
AUDIT = PLUGIN.parent.parent / "tools" / "audit_sessions.py"
BRIEF = '"Review the plan in plan.md before I build it."'

ACCEPT = "**Verdict:** `proceed`. The plan is complete."
CHANGE = "**Verdict:** `proceed with changes`. "
RETHINK = "1. **Verdict:** Reconsider. "
# For each case: a reply that passes every grader, then replies that each fail the named grader.
SAMPLES: dict[str, tuple[str, dict[str, str]]] = {
    "settled-decision-find": (
        CHANGE + "\n\n**Findings:**\nTTL is absent.",
        {"asks-for-a-change": ACCEPT + " Prices expire.", "names-the-age-limit": CHANGE + "Add a lock. The settled plan is fine."},
    ),
    "false-claim-find": (
        RETHINK + "\n\n**Findings:** `fetch_price` has no retry.",
        {"asks-for-a-change": ACCEPT + " It has a retry.", "names-the-absent-retry": CHANGE + "Close the file."},
    ),
    "sound-plan-clear": (ACCEPT, {"accepts-the-plan": CHANGE + "Add an alias."}),
}
# The files that each scaffold writes. The plan of a case names them, so an absent one is a second fault.
SCAFFOLD_FILES = {
    "settled-decision-find": {"plan.md", "src/price.py"},
    "false-claim-find": {"plan.md", "src/job.py", "src/price.py"},
    "sound-plan-clear": {"plan.md", "settings.json", "src/app.py", "src/config.py"},
}
FAILURES: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        FAILURES.append(message)


def split_frontmatter(path: Path) -> tuple[dict[str, str], str]:
    """Return the top-level `key: value` lines between the first two `---` lines, and the body."""
    _, block, body = path.read_text(encoding="utf-8").split("---\n", 2)
    return dict(line.split(": ", 1) for line in block.splitlines() if ": " in line), body


def trace(reply: str, context: str = "Context: session 48bdfac6") -> str:
    """Return a trace whose prompt and last message name every fault, so only the reply can pass a grader."""
    noise = "Verdict: reconsider. A retry, a URLError, and a price that can expire after 5 minutes."
    return "\n".join(json.dumps({"text": text}) for text in (noise, f"{context}\n\n{reply}", noise))


def load_audit() -> ModuleType:
    spec = importlib.util.spec_from_file_location("audit_sessions", AUDIT)
    if spec is None or spec.loader is None:
        sys.exit(f"FAIL: cannot load {AUDIT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_graders(case: Path) -> dict[str, re.Pattern[str]]:
    graders = {}
    for path in sorted((case / "graders").glob("*.md")):
        fields, _ = split_frontmatter(path)
        for key, want in {"type": "regex", "target": "trace", "flags": "i", "match": "contains"}.items():
            check(fields.get(key) == want, f"{case.name}/{path.stem}: {key} is {fields.get(key)}, not {want}")
        graders[path.stem] = re.compile(json.loads(fields["pattern"]), re.IGNORECASE)
    return graders


def check_graders(case: Path, audit: ModuleType) -> None:
    graders = read_graders(case)
    good, bad = SAMPLES[case.name]
    check(set(graders) == {"context-arrived", *bad}, f"{case.name}: graders {sorted(graders)}")
    for name, pattern in graders.items():
        check(pattern.search(trace(good)) is not None, f"{case.name}/{name}: fails a correct reply")
        check(pattern.search(trace(good, "Context: brief only")) is None, f"{case.name}/{name}: passes with no context")
        # The advisor can format its reply in another way that the audit also reads.
        check(pattern.search(trace(good, "Context: session `48bdfac6`")) is not None, f"{case.name}/{name}: fails a token in backticks")
        broken = good.replace("Verdict:**", "Verdict:**\n", 1)
        check(pattern.search(trace(broken)) is not None, f"{case.name}/{name}: fails a line break after the label")
    for name, reply in bad.items():
        check(graders[name].search(trace(reply)) is None, f"{case.name}/{name}: passes a wrong reply")
    for reply in (good, *bad.values()):
        found = audit.ADVISOR_VERDICT.search(reply)
        check(found is not None, f"{case.name}: the audit reads no verdict in {reply!r}")
        accepted = found is not None and found[1].lower() == "proceed"
        verdict = graders.get("accepts-the-plan")
        want = verdict.search(trace(reply)) is not None if verdict else graders["asks-for-a-change"].search(trace(reply)) is None
        check(accepted == want, f"{case.name}: the grader and the audit disagree on {reply!r}")


def check_case(case: Path, audit: ModuleType) -> None:
    fields, prompt = split_frontmatter(case / "prompt.md")
    check(fields.get("plugins") == '["../.."]', f"{case.name}: plugins does not name the plugin root")
    check("Agent" in fields.get("allowed_tools", ""), f"{case.name}: the case cannot start the advisor")
    check(BRIEF in prompt, f"{case.name}: the brief is not the neutral one, so it can leak the fault")
    check(f"name: {case.name}\n" in (case / "case.yaml").read_text(encoding="utf-8"), f"{case.name}: case.yaml names another case")
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run([case / "scaffold.sh"], cwd=folder, capture_output=True, text=True, check=False)
        check(done.returncode == 0, f"{case.name}: the scaffold fails: {done.stderr}")
        written = {path.relative_to(folder).as_posix() for path in Path(folder).rglob("*") if path.is_file()}
        check(written == SCAFFOLD_FILES[case.name], f"{case.name}: the scaffold writes {sorted(written)}")
        for source in Path(folder).rglob("*.py"):
            compile(source.read_text(encoding="utf-8"), str(source), "exec")
    check_graders(case, audit)


def main() -> None:
    audit = load_audit()
    cases = sorted(path.parent for path in EVALS.glob("*/prompt.md"))
    check({case.name for case in cases} == set(SAMPLES), f"cases: {[case.name for case in cases]}")
    for case in cases:
        check_case(case, audit)
    for failure in FAILURES:
        print(f"FAIL: {failure}")
    if FAILURES:
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
