"""Read the `feedback_loop` option of the writing plugin in a hook.

The feedback loop stores drafts, the text that the user sent, and the user's requests between them,
and that text can hold messages to coworkers and client text. So the loop runs only for a user who
turns the option on, and the option is off by default in `plugin.json`.

Claude Code exports each option to a hook process as `CLAUDE_PLUGIN_OPTION_<KEY>`, and it passes the
value through `String()`, so a boolean `true` arrives as the text `true`. An option that the user
never set can be absent from the environment, and an absent option reads as off. A skill reads the
same option through `${user_config.feedback_loop}`, which Claude Code fills with the default when
the user never set it.
"""

import os
from collections.abc import Mapping

OPTION = "CLAUDE_PLUGIN_OPTION_FEEDBACK_LOOP"


def enabled(environ: Mapping[str, str] = os.environ) -> bool:
    """Answer whether the user turned the feedback loop on. The check ignores case and spaces."""
    return environ.get(OPTION, "").strip().lower() == "true"
