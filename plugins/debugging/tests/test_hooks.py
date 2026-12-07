#!/usr/bin/env python3
"""Run each command in hooks.json through a shell, the way Claude Code runs it.

The plugin root holds a space, because a teammate's home folder can hold one. The `SessionStart`
output must name the path of the core and carry the whole core as `additionalContext`, and each
subagent but a fork and `Explore` must get the same text from `SubagentStart`. If the core
is gone, that hook must print nothing and exit 0. Claude Code replaces an `additionalContext` over
10,000 characters with a file path and a preview, so the output must stay under that cap
(https://code.claude.com/docs/en/hooks.md). The `UserPromptSubmit` reminder must name the table
header that rule 3 of the core sets, because the audit and the eval graders find the table by it.

Run: uv run --no-project --python ">=3.14" plugins/debugging/tests/test_hooks.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = "debugging-core.md"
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
    payload = json.dumps({"hook_event_name": event, "prompt": "hi", "agent_type": agent}) if raw is None else raw
    return subprocess.run(["/bin/sh", "-c", commands[0]], input=payload, env=env, capture_output=True, text=True, check=False)


def check_guide_hook(plugin_root: Path, start: str) -> None:
    """A subagent gets the session text, a fork and `Explore` get nothing, and odd input still gets the core."""
    check(context(run_hook(plugin_root, "SubagentStart"), "SubagentStart") == start, "a subagent gets another context")
    for agent in ("fork", "Explore"):
        done = run_hook(plugin_root, "SubagentStart", agent)
        check(done.returncode == 0 and done.stdout == "", f"{agent}: exit {done.returncode}, output {done.stdout[:60]!r}")
    for raw in ("", "[]", "not json"):
        check(context(run_hook(plugin_root, "SessionStart", raw=raw), "SessionStart") == start, f"input {raw!r} drops the core")


def context(done: subprocess.CompletedProcess[str], event: str) -> str:
    check(done.returncode == 0, f"{event} hook exits {done.returncode}: {done.stderr}")
    output = json.loads(done.stdout)["hookSpecificOutput"]
    check(output["hookEventName"] == event, f"event name: {output['hookEventName']}")
    return output["additionalContext"]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_root = Path(tmp) / "plugin root"
        shutil.copytree(ROOT, plugin_root, ignore=shutil.ignore_patterns("__pycache__", "evals"))
        guide = plugin_root / "guides" / CORE
        core = guide.read_text(encoding="utf-8")

        start = context(run_hook(plugin_root, "SessionStart"), "SessionStart")
        check(str(guide) in start.splitlines()[0], f"the first line does not name {guide}: {start.splitlines()[0]!r}")
        check(start.endswith(core), "additionalContext does not end with the whole core")
        check(len(start) <= CONTEXT_CAP, f"the output holds {len(start)} characters, over the hook cap of {CONTEXT_CAP}")

        check_guide_hook(plugin_root, start)

        reminder = context(run_hook(plugin_root, "UserPromptSubmit"), "UserPromptSubmit")
        check("Put `Hypothesis` in the first header cell" in core, "rule 3 of the core no longer names the `Hypothesis` header")
        check("Hypothesis table" in reminder, f"the reminder does not name the Hypothesis table: {reminder!r}")

        guide.unlink()
        done = run_hook(plugin_root, "SessionStart")
        check(done.returncode == 0 and done.stdout == "", f"hook with no core: exit {done.returncode}, output {done.stdout!r}")
    print("ALL PASS")


if __name__ == "__main__":
    main()
