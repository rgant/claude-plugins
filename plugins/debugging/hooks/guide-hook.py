#!/usr/bin/env python3
"""SessionStart and SubagentStart hook. Adds the debugging core to the context of each session.

A plugin cannot load a `CLAUDE.md`, so this hook is how an install alone loads the core. It also
lets `claude plugin eval` compare a session with the core against a session without it, because
the no-plugin arm of an eval run drops the hook. A clear or a compact
loads the core again.

An `@` import shows the path of the file it loads, but `additionalContext` does not. Rule 10 puts
the path of the core in each brief, and the core points at `debugging.md` next to it, so the hook
names the path above the text.


A fresh subagent does not get the context of a `SessionStart` hook, so `hooks.json` also runs this
hook on `SubagentStart`. A fork inherits the context of its parent, and `Explore` only searches, so
the hook adds nothing for them. The `SessionStart` matcher leaves out `resume` and `fork`, because
Claude Code keeps the text of the first run in the transcript of those sessions.

If the core cannot be read, the hook prints nothing and exits 0, so a fault never blocks a session.
"""

import json
import sys
from pathlib import Path

GUIDE = Path(__file__).resolve().parent.parent / "guides" / "debugging-core.md"

# Agent types that get no core: a fork inherits it, and `Explore` only searches.
SKIP_AGENTS = frozenset({"fork", "Explore"})


def event_name(raw: str) -> str:
    """Return the event to answer, or an empty string for a subagent that gets no core.

    Input that is not a JSON object counts as `SessionStart`, so a change in the input never
    drops the core from a session.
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
    try:
        guide = GUIDE.read_text(encoding="utf-8")
    except OSError:
        return 0
    context = f"The file {GUIDE} holds the debugging core below.\n\n{guide}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
