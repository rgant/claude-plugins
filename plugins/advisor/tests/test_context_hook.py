#!/usr/bin/env python3
"""Run the command in hooks.json through a shell, the way Claude Code runs it, on fake transcripts.

Run: uv run --no-project --python ">=3.14" plugins/advisor/tests/test_context_hook.py
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Claude Code replaces a longer `additionalContext` with a preview (https://code.claude.com/docs/en/hooks.md).
CONTEXT_CAP = 10_000
HUMAN = {"kind": "human"}
# The text of Claude Code 2.1.358 for a tool call that the user rejects, without and with a reason.
REJECTED = (
    "The user doesn't want to proceed with this tool use. The tool use was rejected (eg. if it was a file edit, "
    "the new_string was NOT written to the file). "
)
NO_REASON = REJECTED + "STOP what you are doing and wait for the user to tell you how to proceed."
WITH_REASON = REJECTED + "To tell you how to proceed, the user said:\n"


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def user(text: object, **extra: object) -> dict[str, object]:
    return {"type": "user", "origin": HUMAN, "message": {"role": "user", "content": text}, **extra}


def claude(text: str) -> dict[str, object]:
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def queued(text: str, kind: str) -> dict[str, object]:
    return {"type": "attachment", "attachment": {"type": "queued_command", "prompt": text, "origin": {"kind": kind}}}


def tool_error(text: str) -> dict[str, object]:
    return user([{"type": "tool_result", "is_error": True, "content": text}], toolUseResult=f"Error: {text}")


def run_hook(plugin_root: Path, raw: str) -> str:
    """Return the context that the hook adds for the input *raw*."""
    config = json.loads((plugin_root / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    (group,) = config["hooks"]["SubagentStart"]
    (hook,) = group["hooks"]
    env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin_root))
    done = subprocess.run(["/bin/sh", "-c", hook["command"]], input=raw, env=env, capture_output=True, text=True, check=False)
    check(done.returncode == 0, f"exit {done.returncode}: {done.stderr}")
    output = json.loads(done.stdout)["hookSpecificOutput"]
    check(output["hookEventName"] == "SubagentStart", f"event name: {output['hookEventName']}")
    return output["additionalContext"]


def context_of(plugin_root: Path, records: list[dict[str, object]], tail: str = "") -> str:
    transcript = plugin_root.parent / "session.jsonl"
    transcript.write_text("".join(json.dumps(record) + "\n" for record in records) + tail, encoding="utf-8")
    return run_hook(plugin_root, json.dumps({"hook_event_name": "SubagentStart", "transcript_path": str(transcript)}))


def check_matcher() -> None:
    """The matcher must name the agent as Claude Code does, or the hook never runs."""
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["name"]
    agent = re.search(r"^name: (\S+)$", (ROOT / "agents" / "advisor.md").read_text(encoding="utf-8"), re.MULTILINE)
    config = json.loads((ROOT / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    matcher = config["hooks"]["SubagentStart"][0]["matcher"]
    check(agent is not None and re.search(matcher, f"{plugin}:{agent[1]}") is not None, f"{matcher} misses the agent")
    check(re.search(matcher, f"{plugin}:advisor-two") is None, f"{matcher} matches another agent")


def check_messages(root: Path) -> None:
    """Only the words of the user appear, each with the reply that it answers."""
    notes = {"Which store?": {"notes": "Keep the schema."}}
    answers = {"toolUseResult": {"answers": {"Which store?": "Postgres", "Which port?": "5432"}, "annotations": notes}}
    result = [{"type": "tool_result", "content": "RAW RESULT"}]
    context = context_of(
        root,
        [
            user("Add a cache."),
            claude("Do you want a 5 minute limit?"),
            user("yes"),
            user(result, **answers),
            queued("Never touch the schema.", "human"),
            user([{"type": "text", "text": "Use the old client."}]),
            tool_error(NO_REASON),
            tool_error("Exit code 1\nthe user said:\nTOOL OUTPUT"),
            tool_error(WITH_REASON + "Keep the old schema.\nAdd no column."),
            queued("PEER TEXT", "peer"),
            user("NOTICE", origin={"kind": "task-notification"}),
            user("SKILL TEXT", isMeta=True),
            user("SUMMARY", isCompactSummary=True),
            user("SIDE", isSidechain=True),
            user("<local-command-stdout>LOCAL</local-command-stdout>", origin=None),
        ],
        tail='{"type": "user", "mess',
    )
    messages = context.split("\n\n", 1)[1]
    expected = (
        "User: Add a cache.\n\n"
        "Claude, before this message: Do you want a 5 minute limit?\nUser: yes\n\n"
        "User: Which store? -> Postgres (note: Keep the schema.)\nWhich port? -> 5432\n\n"
        "User: Never touch the schema.\n\n"
        "User: Use the old client.\n\n"
        "User: [rejected a tool call] Keep the old schema.\nAdd no column."
    )
    check(messages == expected, f"messages: {messages!r}")
    check(re.search(r"^Context token: [0-9a-f]{8}$", context, re.MULTILINE) is not None, "no token")
    check(str(root.parent / "session.jsonl") in context, "no transcript path")


def check_rewind(root: Path) -> None:
    """A message that the user rewound and typed again is not a decision, and neither is what followed it."""

    def linked(record: dict[str, object], uuid: str, parent: str | None) -> dict[str, object]:
        return {**record, "uuid": uuid, "parentUuid": parent}

    result = [{"type": "tool_result", "content": "RAW RESULT"}]
    context = context_of(
        root,
        [
            linked(user("Clean up the tables."), "a", None),
            linked(claude("Which ones?"), "b", "a"),
            linked(user("Drop the old table."), "c", "b"),
            linked(claude("Dropped. And the index?"), "d", "c"),
            linked(user("Drop it too."), "e", "d"),
            linked(user("Keep the old table."), "f", "b"),
            # A tool result that shares a parent with a message replaces nothing.
            linked(user(result, toolUseResult={"answers": {"Which day?": "Monday"}}), "g", "b"),
            # Claude Code can break the chain of parents, so a message with an unknown parent stays.
            linked(user("Ship it."), "h", "gone"),
            linked(user("Then stop."), "i", None),
        ],
    )
    expected = (
        "User: Clean up the tables.\n\n"
        "Claude, before this message: Which ones?\nUser: Keep the old table.\n\n"
        "User: Which day? -> Monday\n\n"
        "User: Ship it.\n\n"
        "User: Then stop."
    )
    messages = context.split("\n\n", 1)[1]
    check(messages == expected, f"messages after a rewind: {messages!r}")


def check_long_session(root: Path) -> None:
    """A long session stays under the cap and keeps the task and the newest message, emoji included."""
    middle = [record for number in range(60) for record in (claude("r" * 5_000), user(f"step {number} " + "\N{PARTY POPPER}" * 400))]
    context = context_of(root, [user("THE TASK"), *middle, user("START" + "x" * 30_000 + "THE QUESTION")])
    units = len(context.encode("utf-16-le")) // 2
    check(units <= CONTEXT_CAP, f"{units} characters, over the cap of {CONTEXT_CAP}")
    check("User: THE TASK" in context, "the first message is gone")
    check("User: START" in context and context.endswith("THE QUESTION"), "the newest message lost its start or its end")
    check("step 59 " in context and "step 0 " not in context, "the newest messages do not come first")
    check(re.search(r"^\[\d+ messages left out here\.", context, re.MULTILINE) is not None, "the gap has no mark")


def check_token(root: Path) -> None:
    """The token follows the messages, so a token from an earlier run does not pass for a new one."""
    one, again, other = (context_of(root, [user(text)]) for text in ("a", "a", "b"))
    check(one == again, "the same messages give another context")
    check(one.splitlines()[2] != other.splitlines()[2], "other messages give the same token")


def check_faults(root: Path) -> None:
    missing = json.dumps({"transcript_path": str(root / "missing.jsonl")})
    for raw in ("", "[]", "{}", '{"transcript_path": null}', missing):
        check("`Context: brief only`" in run_hook(root, raw), f"input {raw!r} does not report the lost context")
    check("`Context: brief only`" in context_of(root, [claude("hi")]), "a session with no message does not report it")


def main() -> None:
    check_matcher()
    with tempfile.TemporaryDirectory() as tmp:
        # A home folder can hold a space.
        root = Path(tmp) / "plugin root"
        shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("__pycache__"))
        check_messages(root)
        check_rewind(root)
        check_long_session(root)
        check_token(root)
        check_faults(root)
    print("ALL PASS")


if __name__ == "__main__":
    main()
