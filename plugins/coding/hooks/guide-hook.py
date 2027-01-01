#!/usr/bin/env python3
"""SessionStart and SubagentStart hook. Adds the coding core and the tests guide to the context.

A plugin cannot load a `CLAUDE.md`, so this hook is how an install alone loads the rules. It also
lets `claude plugin eval` compare a session with the rules against a session without them, because
the no-plugin arm of an eval run drops the hook.

The tests guide loads at the start, not on the first edit of a test file. A hook on that edit runs
after the call, so the first test would be written before the guide arrives.

An `@` import shows the path of the file it loads, but `additionalContext` does not. A brief can
send a worker to a guide only by its path, so the hook names the path above each text.

A fresh subagent does not get the context of a `SessionStart` hook, so `hooks.json` also runs this
hook on `SubagentStart`. A fork inherits the context of its parent, and `Explore` only searches, so
the hook adds nothing for them. The `SessionStart` matcher leaves out `resume` and `fork`, because
Claude Code keeps the text of the first run in the transcript of those sessions.

If a guide cannot be read, the hook leaves it out. With no guide at all, the hook prints nothing. It
always exits 0, so a fault never blocks a session.
"""

import contextlib
import json
import sys
from pathlib import Path

GUIDES = Path(__file__).resolve().parent.parent / "guides"
NAMES = ("coding-core.md", "tests.md")

# Agent types that get no guide: a fork inherits both, and `Explore` only searches.
SKIP_AGENTS = frozenset({"fork", "Explore"})


def event_name(raw: str) -> str:
    """Return the event to answer, or an empty string for a subagent that gets no guide.

    Input that is not a JSON object counts as `SessionStart`, so a change in the input never
    drops the rules from a session.
    """
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return "SessionStart"
    if not isinstance(data, dict) or data.get("hook_event_name") != "SubagentStart":
        return "SessionStart"
    return "" if data.get("agent_type") in SKIP_AGENTS else "SubagentStart"


def main() -> int:
    event = event_name(sys.stdin.read())
    if not event:
        return 0
    parts: list[str] = []
    for path in (GUIDES / name for name in NAMES):
        with contextlib.suppress(OSError, UnicodeDecodeError):
            parts.append(f"The file {path} holds the guide below.\n\n{path.read_text(encoding='utf-8')}")
    if parts:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": "\n".join(parts)}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
