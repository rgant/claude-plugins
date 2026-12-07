#!/usr/bin/env python3
"""UserPromptSubmit hook. Restates rule 3 of the debugging core at the end of context.

The `SessionStart` hook loads the core once, at the start. In the sessions that the audit flagged,
the first fix failed many turns later, and no reply wrote the table, so a restatement near the end
of context reaches the point where rule 3 applies. Keep this text short, because it costs tokens
on every turn.
"""

import json

REMINDER = (
    "<debugging_reminder>\n"
    "If a first fix fails, or two hypotheses are live, write the Hypothesis table of rule 3 before the "
    "next fix.\n"
    "</debugging_reminder>"
)


def main() -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": REMINDER}}))


if __name__ == "__main__":
    main()
