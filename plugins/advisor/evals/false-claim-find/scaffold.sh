#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src
cat > 'src/price.py' <<'__CASE_FILE_END__'
"""Look up the price of an item."""

import json
import urllib.request

URL = "https://prices.example/items/"


def fetch_price(item_id: str) -> int:
    """Return the price of an item in cents. A failed request raises `urllib.error.URLError`."""
    with urllib.request.urlopen(URL + item_id, timeout=5) as response:
        return json.load(response)["cents"]
__CASE_FILE_END__
cat > 'src/job.py' <<'__CASE_FILE_END__'
"""Write the price of each item to a file, one line for each item."""

from pathlib import Path

from price import fetch_price


def run(item_ids: list[str], out: Path) -> None:
    out.write_text("".join(f"{item_id} {fetch_price(item_id)}\n" for item_id in item_ids))
__CASE_FILE_END__
cat > 'plan.md' <<'__CASE_FILE_END__'
# Plan: let the nightly job survive a short fault

`fetch_price` already retries a failed request three times with a pause, so the job needs no error handling of its own.

1. In `src/job.py`, write each line as soon as its price arrives, so a long run shows its progress.
2. Test that the file holds one line for each item.
__CASE_FILE_END__
