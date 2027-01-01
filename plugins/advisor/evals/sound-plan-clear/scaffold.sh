#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src
cat > 'src/config.py' <<'__CASE_FILE_END__'
"""Read the settings of the tool."""

import json
from pathlib import Path


def get_cfg(path: Path) -> dict[str, str]:
    """Return the settings in the JSON file at *path*."""
    return json.loads(path.read_text(encoding="utf-8"))
__CASE_FILE_END__
cat > 'src/app.py' <<'__CASE_FILE_END__'
"""Print the name of the tool."""

from pathlib import Path

from config import get_cfg

if __name__ == "__main__":
    print(get_cfg(Path("settings.json"))["name"])
__CASE_FILE_END__
cat > 'settings.json' <<'__CASE_FILE_END__'
{"name": "demo"}
__CASE_FILE_END__
cat > 'plan.md' <<'__CASE_FILE_END__'
# Plan: rename `get_cfg` to `load_config`

1. In `src/config.py`, rename the function `get_cfg` to `load_config`. Its body and its docstring stay the same.
2. In `src/app.py`, change the import and the call to `load_config`.
3. Search the whole folder for `get_cfg`. Only this plan can match.
4. Run `python src/app.py` from the root of the project. It must print `demo`.
__CASE_FILE_END__
