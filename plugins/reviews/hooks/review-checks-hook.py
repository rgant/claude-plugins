#!/usr/bin/env python3
"""SessionStart hook. Adds the review checks guide to the context of each session.

A plugin cannot load a `CLAUDE.md`, so this hook is how an install alone loads the guide. It also
lets `claude plugin eval` compare a review with the guide against a review without it, because
the no-plugin arm of an eval run drops the hook. A clear or a compact
loads the guide again. The matcher leaves out `resume` and `fork`, because Claude Code keeps the text
of the first run in the transcript of those sessions.

If the guide cannot be read, the hook prints nothing and exits 0, so a fault never blocks a
session.
"""

import json
import sys
from pathlib import Path

GUIDE = Path(__file__).resolve().parent.parent / "guides" / "review-checks.md"


def main() -> int:
    try:
        guide = GUIDE.read_text(encoding="utf-8")
    except OSError:
        return 0
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": guide}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
