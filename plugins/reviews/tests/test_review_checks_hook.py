#!/usr/bin/env python3
"""Run the SessionStart command in hooks.json through a shell, the way Claude Code runs it.

The plugin root holds a space, because a teammate's home folder can hold one. The output must carry
the whole guide as `additionalContext`. If the guide is gone, the hook must print nothing and exit 0.
Claude Code replaces an `additionalContext` over 10,000 characters with a file path and a preview,
so the guide must stay under that cap (https://code.claude.com/docs/en/hooks.md).

Run: uv run --no-project --python ">=3.14" plugins/reviews/tests/test_review_checks_hook.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTEXT_CAP = 10_000


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def run_hook(plugin_root: Path) -> subprocess.CompletedProcess[str]:
    config = json.loads((plugin_root / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    commands = [hook["command"] for group in config["hooks"]["SessionStart"] for hook in group["hooks"]]
    check(len(commands) == 1, f"SessionStart commands: {commands}")
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin_root))
    return subprocess.run(
        ["/bin/sh", "-c", commands[0]], input=json.dumps({"source": "startup"}), env=env, capture_output=True, text=True, check=False
    )


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_root = Path(tmp) / "plugin root"
        shutil.copytree(ROOT, plugin_root, ignore=shutil.ignore_patterns("__pycache__", "evals"))

        done = run_hook(plugin_root)
        check(done.returncode == 0, f"hook exits {done.returncode}: {done.stderr}")
        output = json.loads(done.stdout)["hookSpecificOutput"]
        check(output["hookEventName"] == "SessionStart", f"event name: {output['hookEventName']}")
        guide = (ROOT / "guides" / "review-checks.md").read_text(encoding="utf-8")
        check(output["additionalContext"] == guide, "additionalContext is not the whole guide")
        check(len(guide) <= CONTEXT_CAP, f"the guide holds {len(guide)} characters, over the hook cap of {CONTEXT_CAP}")

        (plugin_root / "guides" / "review-checks.md").unlink()
        done = run_hook(plugin_root)
        check(done.returncode == 0 and done.stdout == "", f"hook with no guide: exit {done.returncode}, output {done.stdout!r}")
    print("ALL PASS")


if __name__ == "__main__":
    main()
