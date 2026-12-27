#!/usr/bin/env python3
"""Run each command in hooks.json through a shell, the way Claude Code runs it.

The plugin root holds a space, because a teammate's home folder can hold one. The output must carry
the whole guide as `additionalContext` for a session, after a pointer to `second-opinion.md` and the
ledger command. Each subagent other than a fork and `Explore` must get the guide alone, because only
the main session runs the ledger. If the guide is gone, the hook must print nothing and exit 0. Claude Code replaces an
`additionalContext` over 10,000 characters with a file path and a preview, so the guide must stay
under that cap (https://code.claude.com/docs/en/hooks.md).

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


def run_hook(
    plugin_root: Path, event: str, agent: str = "general-purpose", raw: str | None = None, data: str = ""
) -> subprocess.CompletedProcess[str]:
    """Run the command of *event* with the input that Claude Code sends, or with *raw* in its place."""
    config = json.loads((plugin_root / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    check(event in config["hooks"], f"hooks.json registers no {event} hook")
    commands = [hook["command"] for group in config["hooks"][event] for hook in group["hooks"]]
    check(len(commands) == 1, f"{event} commands: {commands}")
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin_root), CLAUDE_PLUGIN_DATA=data)
    payload = json.dumps({"hook_event_name": event, "source": "startup", "agent_type": agent}) if raw is None else raw
    return subprocess.run(["/bin/sh", "-c", commands[0]], input=payload, env=env, capture_output=True, text=True, check=False)


def context(done: subprocess.CompletedProcess[str], event: str) -> str:
    check(done.returncode == 0, f"{event} hook exits {done.returncode}: {done.stderr}")
    output = json.loads(done.stdout)["hookSpecificOutput"]
    check(output["hookEventName"] == event, f"event name: {output['hookEventName']}")
    return output["additionalContext"]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        plugin_root = Path(tmp) / "plugin root"
        shutil.copytree(ROOT, plugin_root, ignore=shutil.ignore_patterns("__pycache__", "evals"))
        guide = (ROOT / "guides" / "review-checks.md").read_text(encoding="utf-8")
        script = plugin_root.resolve() / "scripts" / "review_ledger.py"

        start = context(run_hook(plugin_root, "SessionStart"), "SessionStart")
        check(start.endswith(guide), "a session does not get the whole guide")
        pointer, command_line = start.splitlines()[:2]
        steps = Path(pointer.partition("`")[2].partition("`")[0])
        check(steps == plugin_root.resolve() / "guides" / "second-opinion.md", f"the first line names {steps}")
        check(steps.is_file(), f"the first line names a file that does not exist: {steps}")
        check(str(script) in command_line, f"the second line does not name {script}: {command_line!r}")
        check(len(start) <= CONTEXT_CAP, f"the output holds {len(start)} characters, over the hook cap of {CONTEXT_CAP}")

        # The model runs the printed command in a shell, so a quote or a `$` in a path must reach the
        # script unchanged.
        data = Path(tmp) / 'data "dir" $HOME'
        with_data = context(run_hook(plugin_root, "SessionStart", data=str(data)), "SessionStart")
        command = with_data.splitlines()[1].partition("`")[2].rpartition("`")[0]
        review = "--repo acme/app --pr 1 --sha " + "a" * 40
        done = subprocess.run(["/bin/sh", "-c", f"{command} gate {review}"], capture_output=True, text=True, check=False)
        check(done.returncode == 0, f"the printed command fails: {done.stderr}")
        check((data / "review-ledger.jsonl").exists(), f"the printed command does not write to {data}: {command!r}")

        sub = context(run_hook(plugin_root, "SubagentStart"), "SubagentStart")
        check(sub == guide, "a subagent does not get the guide alone")
        check("second-opinion" not in sub and "ledger" not in sub, "a subagent gets the ledger steps")
        for agent in ("fork", "Explore"):
            done = run_hook(plugin_root, "SubagentStart", agent)
            check(done.returncode == 0 and done.stdout == "", f"{agent}: exit {done.returncode}, output {done.stdout[:60]!r}")
        for raw in ("", "[]", "not json"):
            check(context(run_hook(plugin_root, "SessionStart", raw=raw), "SessionStart") == start, f"input {raw!r} drops the guide")

        (plugin_root / "guides" / "review-checks.md").unlink()
        done = run_hook(plugin_root, "SessionStart")
        check(done.returncode == 0 and done.stdout == "", f"hook with no guide: exit {done.returncode}, output {done.stdout!r}")
    print("ALL PASS")


if __name__ == "__main__":
    main()
