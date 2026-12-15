#!/usr/bin/env python3
"""SessionStart and SubagentStart hook. Adds the review checks guide to the context of each session.

A plugin cannot load a `CLAUDE.md`, so this hook is how an install alone loads the guide. It also
lets `claude plugin eval` compare a review with the guide against a review without it, because
the no-plugin arm of an eval run drops the hook. A clear or a compact loads the guide again. The
matcher leaves out `resume` and `fork`, because Claude Code keeps the text of the first run in the
transcript of those sessions.

For a session, the hook puts the ledger command above the guide. Hook context gets no
`${CLAUDE_PLUGIN_ROOT}` substitution, so the command names the full path of the script, and it sets
`CLAUDE_PLUGIN_DATA` when the hook has it, so every run of the command writes to one ledger.

A review hands its work to subagents, and a fresh subagent does not get the context of a
`SessionStart` hook. So `hooks.json` also runs this hook on `SubagentStart`. A subagent gets the
guide without its "Second opinion" section, because only the main session runs the ledger, and a
second gate run would start a second Gemini pass. A fork inherits the context of its parent, and
`Explore` only searches, so the hook adds nothing for them.

If the guide cannot be read, the hook prints nothing and exits 0, so a fault never blocks a
session.
"""

import json
import os
import shlex
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
GUIDE = PLUGIN / "guides" / "review-checks.md"
LEDGER = PLUGIN / "scripts" / "review_ledger.py"

# Agent types that get no guide: a fork inherits it, and `Explore` only searches.
SKIP_AGENTS = frozenset({"fork", "Explore"})
SUBAGENT_CUT = "\n## Second opinion\n"


def event_name(raw: str) -> str:
    """Return the event to answer, or an empty string for a subagent that gets no guide.

    Input that is not a JSON object counts as `SessionStart`, so a change in the input never
    drops the guide from a session.
    """
    try:
        data = json.loads(raw or "{}")
    except ValueError:
        return "SessionStart"
    if not isinstance(data, dict) or data.get("hook_event_name") != "SubagentStart":
        return "SessionStart"
    return "" if data.get("agent_type") in SKIP_AGENTS else "SubagentStart"


def ledger_command() -> str:
    data = os.environ.get("CLAUDE_PLUGIN_DATA", "")
    prefix = f"CLAUDE_PLUGIN_DATA={shlex.quote(data)} " if data else ""
    return f"{prefix}uv run --no-project --quiet --python {shlex.quote('>=3.14')} {shlex.quote(str(LEDGER))}"


def main() -> int:
    event = event_name(sys.stdin.read())
    if not event:
        return 0
    try:
        guide = GUIDE.read_text(encoding="utf-8")
    except OSError:
        return 0
    if event == "SubagentStart":
        # "Second opinion" is the last section of the guide, and the hook test checks that.
        context = guide.partition(SUBAGENT_CUT)[0]
    else:
        context = f"The review ledger command is `{ledger_command()}`.\n\n{guide}"
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": context}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
