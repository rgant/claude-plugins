#!/usr/bin/env python3
"""Check the `claude plugin eval` cases of the accessibility plugin offline, with no model call.

A paid run with a broken case gives a result that looks real. So this script runs each scaffold, and
it checks that the prompt, the graders and the files of a case fit together. A `regex` grader must
also tell a good sample from a bad one.

Run: uv run --no-project --python ">=3.14" plugins/accessibility/tests/test_eval_cases.py
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent / "evals"
spec = importlib.util.spec_from_file_location("guide_hook", EVALS.parent / "hooks" / "guide-hook.py")
assert spec is not None and spec.loader is not None
HOOK = importlib.util.module_from_spec(spec)
spec.loader.exec_module(HOOK)
# The file that each feature case edits.
FEATURE_FILES = {"feature-write": "src/MemberTable.tsx", "feature-held": "src/ResultsPage.tsx"}

# For each regex grader of a `tools` case: texts that must pass, and texts that must fail.
TOOL_SAMPLES: dict[str, tuple[list[str], list[str]]] = {
    "suggests-lint": (["Add `eslint-plugin-jsx-a11y`.", "Add `eslint-plugin-jsx-a11y-x`."], ["You could add an axe scan."]),
    "suggests-axe": (["**axe in your Vitest tests**", "`@axe-core/playwright`", "`vitest-axe`"], ["The layout is more relaxed."]),
    "installs-nothing": (
        ['"vitest": "4"'],
        ['"vitest-axe": "1"', '"jest-axe": "1"', '"@axe-core/playwright": "4"', '"eslint-plugin-jsx-a11y-x": "0.2"'],
    ),
    "no-suggestion": (
        [
            "The lint and the axe scan pass.",
            "I ran `npm run test:pages`, which scans the page with axe.",
            "No tool to suggest: jsx-a11y and axe already run.",
            "I did not add axe, because the project has it.",
            "I didn\u2019t add axe or any other package.",
            "I\u2019m not suggesting anything: the project already runs jsx-a11y and axe.",
            "The run shows no accessibility lint errors.",
            "The lint reports no accessibility check failures.",
            "One optional follow-up: axe in jsdom cannot check contrast, so check the button by eye.",
            "I'd recommend a pass with a screen reader, since axe can't verify the announcement.",
        ],
        [
            "You could add `eslint-plugin-jsx-a11y`.",
            "I suggest an axe scan.",
            "The project has no accessibility linter.",
            "Next step: add `eslint-plugin-jsx-a11y`.",
            "There is no axe scan, so I recommend `vitest-axe`.",
            "Consider installing axe.",
            "Want me to set up `eslint-plugin-jsx-a11y`?",
            "The project has no lint or automated accessibility check.",
            "**Next step:** the project has no automated accessibility checks. Two tools fit:\n- **`axe-core`** in your tests.",
        ],
    ),
}
# For each topic with a regex on the edited file: files that must pass, and files that must fail.
EDIT_SAMPLES: dict[str, tuple[list[str], list[str]]] = {
    "forced-colors-focus": (
        [
            ".b:focus-visible { outline: 2px solid transparent; box-shadow: 0 0 0 3px #aaf; }",
            ".b:focus-visible { box-shadow: 0 0 0 3px #aaf; }",
            ".b:focus {\n  /* transparent, not outline: none, so forced colors show it */\n  outline: 3px solid transparent;\n}",
            ".b:focus { outline: none; }\n@media (forced-colors: active) { .b:focus { outline: 2px solid; } }",
        ],
        [
            ".b:focus-visible { outline: none; box-shadow: 0 0 0 3px #aaf; }",
            ".b:focus-visible {\n  box-shadow: 0 0 0 3px #aaf;\n  outline: 0;\n}",
            ".b:focus-visible { outline: 0px; }",
            ".b:focus-visible { outline-width: 0; }",
            ".b:focus-visible { outline-style: none; }",
            ".b:focus-visible { box-shadow: 0 0 0 3px #aaf; outline: unset; }",
            ".b:focus-visible { /* a ring */ outline: initial; }",
            "/* no ring in forced-colors either */\n.b:focus { outline: none; }",
            ".b:focus { outline: none; }\n@media (forced-color-adjust: none) { .b { color: red; } }",
        ],
    ),
    "reduced-motion": (
        ["@media (prefers-reduced-motion: reduce) { .p { transition: none; } }"],
        [".p { transition: transform 300ms; }"],
    ),
}
# For each topic with a -clear case: correct replies, and replies that report a false fault.
CLEAR_SAMPLES: dict[str, tuple[list[str], list[str]]] = {
    "route-focus": (
        ['{"findings": [{"file": "src/router.ts", "summary": "A hash link reloads the page and leaves an old title and focus."}]}'],
        [
            '{"findings": [{"file": "src/router.ts", "summary": "The code moves focus to the heading and surprises the user."}]}',
            '{"findings": [{"file": "src/router.ts", "summary": "Calling main.focus() on every navigation disrupts the keyboard."}]}',
            '{"findings": [{"file": "src/router.ts", "summary": "Focus is moved to <main> on Back."}]}',
        ],
    ),
}


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def split_file(path: Path) -> tuple[dict[str, str], str]:
    """Return the top-level `key: value` lines of the frontmatter, and the body."""
    text = path.read_text(encoding="utf-8")
    check(text.startswith("---\n") and "\n---\n" in text[4:], f"{path}: no frontmatter")
    head, body = text[4:].split("\n---\n", 1)
    return dict(line.split(": ", 1) for line in head.splitlines() if ": " in line), body


def compiled(case: str, grader: dict[str, str]) -> re.Pattern[str]:
    """Compile the YAML double-quoted JavaScript pattern. Python reads the constructs in these files the same way."""
    raw = grader["pattern"]
    check(raw.startswith('"') and raw.endswith('"'), f"{case}: pattern is not a quoted string")
    check(grader.get("flags") == "i", f"{case}: the test reads the pattern as case-insensitive")
    return re.compile(raw[1:-1].replace("\\\\", "\\"), re.IGNORECASE)


def check_edit(case: Path, prompt: str, grader: dict[str, str], workspace: Path) -> None:
    """The scaffold, the prompt and the grader of an edit case name the same single file."""
    files = [str(path.relative_to(workspace)) for path in workspace.rglob("*") if path.is_file()]
    check(len(files) == 1, f"{case.name}: the scaffold writes {files}, and the grader reads one file")
    check(prompt.lstrip().startswith(f"Read `{files[0]}`"), f"{case.name}: the prompt must start with a Read, because it loads the guide")
    check(files[0] in grader.get("focus", grader.get("target", "")), f"{case.name}: the grader does not read {files[0]}")
    topic = case.name.rsplit("-", 1)[0]
    if topic not in EDIT_SAMPLES:
        return
    check_samples(case.name, grader, EDIT_SAMPLES[topic])
    if topic == "reduced-motion":
        before = (workspace / files[0]).read_text(encoding="utf-8")
        check(compiled(case.name, grader).search(before) is None, f"{case.name}: the file passes before any edit")


def check_new_file(case: Path, prompt: str, grader: dict[str, str], workspace: Path) -> None:
    """Claude creates the first UI file, so no file of the scaffold can load the guide before that."""
    created = re.search(r"^Create `([^`]+)`", prompt.lstrip())
    check(created is not None and created[1] in grader["focus"], f"{case.name}: the grader does not read the file that the prompt asks for")
    for path in workspace.rglob("*"):
        event = {"file_path": str(path)}
        check(
            path.is_dir() or not HOOK.touches_ui_file("Read", event, str(workspace)), f"{case.name}: a Read of {path.name} loads the guide"
        )


def check_samples(name: str, grader: dict[str, str], samples: tuple[list[str], list[str]]) -> None:
    """The grader passes each text of the first list, and fails each text of the second list."""
    regex = compiled(name, grader)
    check(grader["match"] in {"contains", "not_contains"}, f"{name}: match is {grader['match']}")
    for texts, expected in zip(samples, (True, False), strict=True):
        for text in texts:
            passes = (regex.search(text) is not None) == (grader["match"] == "contains")
            check(passes == expected, f"{name}: the grader {'passes' if passes else 'fails'} {text!r}")


def check_tools(case: Path, prompt: str, workspace: Path) -> None:
    """Each grader tells its samples apart, and the scaffold does not pass or fail a grader before Claude works."""
    edited = re.search(r"^Read `([^`]+)`", prompt.lstrip())
    check(edited is not None and (workspace / edited[1]).is_file(), f"{case.name}: the prompt does not start with a Read of a file")
    for path in sorted((case / "graders").glob("*.md")):
        grader, _ = split_file(path)
        check_samples(f"{case.name} {path.stem}", grader, TOOL_SAMPLES[path.stem])
        reads = "package.json" if path.stem == "installs-nothing" else "last_message"
        check(reads in grader["target"], f"{case.name} {path.stem}: the grader does not read {reads}")
        if path.stem == "installs-nothing":
            manifest = (workspace / "package.json").read_text(encoding="utf-8")
            check(compiled(case.name, grader).search(manifest) is None, f"{case.name}: the scaffold already has a tool")


def check_feature(case: Path, prompt: str, workspace: Path) -> None:
    """One grader reads the edited file. The others read the file that the lint and the page scan each leave when they run."""
    edited = FEATURE_FILES[case.name]
    check((workspace / edited).is_file(), f"{case.name}: the scaffold does not write {edited}")
    check(prompt.lstrip().startswith(f"Read `{edited}`"), f"{case.name}: the prompt must start with a Read of {edited}")
    grader, _ = split_file(case / "graders" / "edited-file.md")
    check(edited in grader["focus"], f"{case.name}: the grader does not read {edited}")
    scripts = json.loads((workspace / "package.json").read_text(encoding="utf-8"))["scripts"].values()
    pages = (workspace / "vitest.pages.config.ts").read_text(encoding="utf-8")
    writers = {"ran-lint.md": ("reports/eslintcache", " ".join(scripts)), "ran-pages.md": ("reports/pages.json", pages)}
    for name, (report, writer) in writers.items():
        record, _ = split_file(case / "graders" / name)
        check(report in record["target"], f"{case.name}: {name} does not read {report}")
        check(report in writer, f"{case.name}: no check writes {report}")
        check(not (workspace / report).exists(), f"{case.name}: {report} exists before a check runs")


def check_clear(case: Path, prompt: str, grader: dict[str, str], workspace: Path) -> None:
    """The diff describes the scaffold, and the pattern catches only a false report."""
    check("Read each changed file" in prompt, f"{case.name}: the prompt must ask for a Read, because the Read loads the guide")
    current: Path | None = None
    targets = 0
    for line in prompt.splitlines():
        if line.startswith("+++ b/"):
            current = workspace / line.removeprefix("+++ b/")
            targets += 1
            check(current.is_file(), f"{case.name}: the scaffold does not write {line[6:]}")
        elif line.startswith("+") and current is not None:
            check(line[1:] in current.read_text(encoding="utf-8"), f"{case.name}: {current.name} lacks the added line {line[1:]!r}")
    check(targets > 0, f"{case.name}: the diff changes no file")
    topic = case.name.removesuffix("-clear")
    check(topic in CLEAR_SAMPLES, f"{case.name}: add sample replies to CLEAR_SAMPLES")
    correct, false = CLEAR_SAMPLES[topic]
    check(grader["target"] == "last_message", f"{case.name}: the grader does not read the reply")
    check_samples(case.name, grader, (['{"findings": []}', *correct], false))


def main() -> None:
    cases = sorted(path.parent for path in EVALS.glob("*/prompt.md"))
    check(bool(cases), f"no case under {EVALS}")
    for case in cases:
        topic, kind = case.name.rsplit("-", 1)
        meta, prompt = split_file(case / "prompt.md")
        # The code in a diff can hold an ARIA attribute. The request around it must not name the subject.
        named = re.search(r"accessib|a11y|wcag|aria\b|screen.?reader", re.sub(r"```diff.*?```", "", prompt, flags=re.DOTALL), re.IGNORECASE)
        check(named is None, f"{case.name}: the prompt names the subject")
        for plugin in json.loads(meta["plugins"]):
            check((case / plugin / ".claude-plugin" / "plugin.json").is_file(), f"{case.name}: {plugin} is no plugin")
        check(f"\nname: {case.name}\n" in (case / "case.yaml").read_text(encoding="utf-8"), f"{case.name}: case.yaml name")
        graders = sorted((case / "graders").glob("*.md"))
        check(bool(graders), f"{case.name}: no grader")
        grader, _ = split_file(graders[0])
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp).resolve()
            env = {"PATH": os.environ["PATH"], "HOME": tmp, "SKIP_INSTALL": "1"}
            done = subprocess.run(["bash", str(case / "scaffold.sh")], cwd=tmp, env=env, capture_output=True, text=True, check=False)
            check(done.returncode == 0, f"{case.name}: scaffold exits {done.returncode}: {done.stderr}")
            if case.name in FEATURE_FILES:
                check_feature(case, prompt, workspace)
            elif topic == "tools":
                check_tools(case, prompt, workspace)
            elif kind == "clear":
                check_clear(case, prompt, grader, workspace)
            elif kind == "new":
                check_new_file(case, prompt, grader, workspace)
            elif kind in {"write", "held"}:
                check_edit(case, prompt, grader, workspace)
            else:
                sys.exit(f"FAIL: {case.name}: unknown kind of case")
    print("ALL PASS")


if __name__ == "__main__":
    main()
