#!/usr/bin/env python3
"""Regression harness for writing-reminder-hook.py."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "writing-reminder-hook.py"
sys.path.insert(0, str(ROOT / "skills" / "reviewing-edit-feedback"))
from extract_feedback import PASTE_BACK  # noqa: E402

OPTION = "CLAUDE_PLUGIN_OPTION_FEEDBACK_LOOP"


def context(plugin_root: str, *, loop: str | None = "true", hook: Path = HOOK) -> str:
    """Run the hook. *loop* is the value of the `feedback_loop` option, and None leaves it unset."""
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=plugin_root)
    env.pop(OPTION, None)
    if loop is not None:
        env[OPTION] = loop
    proc = subprocess.run([sys.executable, str(hook)], input="{}", capture_output=True, text=True, env=env)
    if proc.returncode != 0 or proc.stderr.strip():
        return "STDERR: " + proc.stderr.strip()
    payload = json.loads(proc.stdout)["hookSpecificOutput"]
    if payload.get("hookEventName") != "UserPromptSubmit":
        return "WRONG EVENT: " + str(payload.get("hookEventName"))
    return str(payload["additionalContext"])


def main() -> None:
    got = context("/plugins/writing")
    unset = context("/plugins/writing", loop=None)
    off = context("/plugins/writing", loop="false")
    with tempfile.TemporaryDirectory() as folder:
        # A copy of the hook with no `lib` folder beside it stands in for a broken library.
        copy = Path(folder) / "hooks" / HOOK.name
        copy.parent.mkdir()
        shutil.copy(HOOK, copy)
        no_lib = context("/plugins/writing", hook=copy)
        # A library that does not parse raises SyntaxError at import, not ImportError.
        (Path(folder) / "lib").mkdir()
        (Path(folder) / "lib" / "feedback_loop.py").write_text("def enabled(:\n", encoding="utf-8")
        broken_lib = context("/plugins/writing", hook=copy)
        (Path(folder) / "lib" / "feedback_loop.py").write_text("raise ValueError('bad')\n", encoding="utf-8")
        failing_lib = context("/plugins/writing", hook=copy)
    checks = [
        (
            "reminder block",
            "<writing_standards>" in got and "</writing_standards>" in got,
        ),
        ("standards pointer", "/plugins/writing/standards.md" in got),
        ("short", len(got.split()) <= 140),
        ("paste-back rule", PASTE_BACK in got),
        ("no paste-back rule when the option is unset", PASTE_BACK not in unset and "<writing_standards>" in unset),
        ("no paste-back rule when the option is false", PASTE_BACK not in off),
        ("reminder without the library", "<writing_standards>" in no_lib and PASTE_BACK not in no_lib),
        ("reminder with a broken library", "<writing_standards>" in broken_lib and PASTE_BACK not in broken_lib),
        ("reminder with a library that fails", "<writing_standards>" in failing_lib and PASTE_BACK not in failing_lib),
        ("core guide pointer", "/plugins/writing/guides/explanations-core.md" in got),
        ("full guide pointer", "/plugins/writing/guides/explanations.md" in got),
        ("names both registers", "procedure" in got and "explanation" in got),
    ]
    failures = 0
    for name, ok in checks:
        if not ok:
            failures += 1
        print(f"{'ok ' if ok else 'FAIL'} {name}")
    if failures:
        print(got)
    print("FAILURES:" if failures else "ALL PASS", failures or "")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
