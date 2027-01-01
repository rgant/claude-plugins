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
cat > 'plan.md' <<'__CASE_FILE_END__'
# Plan: cache the price lookup

1. In `src/price.py`, add a module-level dict that maps an item ID to its price.
2. Add `cached_price(item_id)`. If the dict holds the item, return that price. If not, call `fetch_price` and store the result.
3. In the web server, call `cached_price` in place of `fetch_price`.
4. Test that a second call for the same item makes no second request.
__CASE_FILE_END__
