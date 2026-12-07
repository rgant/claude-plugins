#!/usr/bin/env python3
"""Fail when the plugin list of the feedback form differs from the plugins in the marketplace.

The `plugin` dropdown of `.github/ISSUE_TEMPLATE/feedback.yml` holds a second copy of the plugin
names in `.claude-plugin/marketplace.json`. GitHub reports no error for a stale list, so a user of a
new plugin could not pick its name, and this test is the only check. The test reads the dropdown
with a regex, because the repository has no YAML library and the form keeps one name on each line.

Run: uv run --no-project --python ">=3.14" tests/test_feedback_form.py
"""

import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FORM = REPO / ".github" / "ISSUE_TEMPLATE" / "feedback.yml"
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"

DROPDOWN = re.compile(r"^\s+id: plugin\n(?:.*\n)*?\s+options:\n((?:\s+- .+\n)+)", re.MULTILINE)


def form_plugins(text: str) -> list[str]:
    match = DROPDOWN.search(text)
    if not match:
        print("FAIL the feedback form has no `plugin` dropdown with one option on each line")
        sys.exit(1)
    return [line.strip().removeprefix("- ").strip() for line in match.group(1).splitlines()]


def main() -> None:
    wanted = [plugin["name"] for plugin in json.loads(MARKETPLACE.read_text(encoding="utf-8"))["plugins"]]
    got = form_plugins(FORM.read_text(encoding="utf-8"))
    if sorted(got) != sorted(wanted):
        print(f"FAIL feedback form plugins {got} differ from marketplace plugins {wanted}")
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
