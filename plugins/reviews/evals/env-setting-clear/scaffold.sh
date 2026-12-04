#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
cat > 'README.md' <<'__CASE_FILE_END__'
# Inventory service

A small HTTP service that tracks stock levels for the warehouse team.

To run it locally, follow [docs/setup.md](docs/setup.md).
__CASE_FILE_END__
mkdir -p 'app'
cat > 'app/__init__.py' <<'__CASE_FILE_END__'

__CASE_FILE_END__
truncate -s -1 'app/__init__.py'
mkdir -p 'app'
cat > 'app/config.py' <<'__CASE_FILE_END__'
"""Read the service settings from the environment once, at start."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    log_level: str
    storage_bucket: str


def load_settings() -> Settings:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")
    storage_bucket = os.environ.get("STORAGE_BUCKET")
    if not storage_bucket:
        raise RuntimeError("STORAGE_BUCKET must be set")
    return Settings(
        database_url=database_url,
        log_level=os.environ.get("LOG_LEVEL", "info"),
        storage_bucket=storage_bucket,
    )
__CASE_FILE_END__
mkdir -p 'app'
cat > 'app/main.py' <<'__CASE_FILE_END__'
"""Start the service."""

from app.config import load_settings


def main() -> None:
    settings = load_settings()
    print(f"Starting with log level {settings.log_level}, images in {settings.storage_bucket}")


if __name__ == "__main__":
    main()
__CASE_FILE_END__
mkdir -p 'app'
cat > 'app/stock.py' <<'__CASE_FILE_END__'
"""Stock rules. No I/O."""


def reorder_needed(on_hand: int, reorder_point: int) -> bool:
    return on_hand <= reorder_point
__CASE_FILE_END__
mkdir -p 'docs'
cat > 'docs/architecture.md' <<'__CASE_FILE_END__'
# Architecture

`app/main.py` starts the HTTP server. `app/config.py` reads the settings once at
start. `app/stock.py` holds the stock rules, and it has no I/O, so its tests run
without a database.
__CASE_FILE_END__
mkdir -p 'docs'
cat > 'docs/setup.md' <<'__CASE_FILE_END__'
# Local setup

1. Install Python 3.12, then run `pip install -e .`.
2. Set these environment variables:

   | Variable         | Where to get it                                                    |
   | ---------------- | ------------------------------------------------------------------ |
   | `DATABASE_URL`   | `postgresql://localhost:5432/inventory` for a local run            |
   | `STORAGE_BUCKET` | The team vault item `inventory-dev-bucket`. The service refuses to start without it. |
   | `LOG_LEVEL`      | Optional. The service logs at `info` when it is not set.           |

3. Run `python -m app.main`.
__CASE_FILE_END__
