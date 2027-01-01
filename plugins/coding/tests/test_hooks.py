#!/usr/bin/env python3
"""Run each command in hooks.json through a shell, the way Claude Code runs it.

The plugin root holds a space, because a teammate's home folder can hold one. The `SessionStart`
output must carry each guide whole, with its path above it. Each subagent but a fork and `Explore`
must get the same text from `SubagentStart`. If one guide is gone, the other must still load, and
with no guide the hook must print nothing and exit 0. Claude Code replaces an `additionalContext`
over 10,000 characters with a file path and a preview, so the output must stay under that cap
(https://code.claude.com/docs/en/hooks.md).

Run: uv run --no-project --python ">=3.14" plugins/coding/tests/test_hooks.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = ("coding-core.md", "tests.md")
CONTEXT_CAP = 10_000


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def run_hook(plugin_root: Path, event: str, agent: str = "general-purpose", raw: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run the command of *event* with the input that Claude Code sends, or with *raw* in its place."""
    config = json.loads((plugin_root / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    commands = [hook["command"] for group in config["hooks"][event] for hook in group["hooks"]]
    check(len(commands) == 1, f"{event} commands: {commands}")
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin_root))
    payload = json.dumps({"hook_event_name": event, "agent_type": agent}) if raw is None else raw
    return subprocess.run(["/bin/sh", "-c", commands[0]], input=payload, env=env, capture_output=True, text=True, check=False)


def context(done: subprocess.CompletedProcess[str], event: str) -> str:
    check(done.returncode == 0, f"{event} hook exits {done.returncode}: {done.stderr}")
    output = json.loads(done.stdout)["hookSpecificOutput"]
    check(output["hookEventName"] == event, f"event name: {output['hookEventName']}")
    return output["additionalContext"]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_root = (Path(tmp) / "plugin root").resolve()
        shutil.copytree(ROOT, plugin_root, ignore=shutil.ignore_patterns("__pycache__", "evals"))
        guides = [plugin_root / "guides" / name for name in NAMES]

        start = context(run_hook(plugin_root, "SessionStart"), "SessionStart")
        for guide in guides:
            before, found, _ = start.partition(guide.read_text(encoding="utf-8"))
            check(bool(found), f"{guide.name} is not whole")
            check(str(guide) in before, f"the path of {guide.name} is not above its text")
        check(len(start) <= CONTEXT_CAP, f"the output holds {len(start)} characters, over the hook cap of {CONTEXT_CAP}")

        check(context(run_hook(plugin_root, "SubagentStart"), "SubagentStart") == start, "a subagent gets another context")
        for agent in ("fork", "Explore"):
            done = run_hook(plugin_root, "SubagentStart", agent)
            check(done.returncode == 0 and done.stdout == "", f"{agent}: exit {done.returncode}, output {done.stdout[:60]!r}")
        for raw in ("", "[]", "not json"):
            check(context(run_hook(plugin_root, "SessionStart", raw=raw), "SessionStart") == start, f"input {raw!r} drops the guides")

        core, tests = guides
        tests_text = tests.read_text(encoding="utf-8")
        core.unlink()
        lost = context(run_hook(plugin_root, "SessionStart"), "SessionStart")
        check(tests_text in lost and str(core) not in lost, "a lost core drops the tests guide, or leaves its own path")
        tests.unlink()
        done = run_hook(plugin_root, "SessionStart")
        check(done.returncode == 0 and done.stdout == "", f"hook with no guide: exit {done.returncode}, output {done.stdout!r}")
    print("ALL PASS")


if __name__ == "__main__":
    main()
