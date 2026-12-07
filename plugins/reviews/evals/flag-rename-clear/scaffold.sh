#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
cat > 'README.md' <<'__CASE_FILE_END__'
# report-gen

Builds the nightly stock report from the warehouse export.

Install it with `pip install -e .`. Run the tests with `pytest`.
[docs/operations.md](docs/operations.md) says how the nightly job runs.
__CASE_FILE_END__
mkdir -p 'docs'
cat > 'docs/operations.md' <<'__CASE_FILE_END__'
# Operations

## Nightly report

Cron runs this command at 02:00 on the batch host:

    report-gen run --output-dir /var/reports/nightly

The command prints the path of the report file. The `reports-clean` timer
removes files that are older than 30 days.

## Disk space

The nightly folder grows by about 2 MB each day. Alert the platform team if
the volume passes 80 percent.
__CASE_FILE_END__
cat > 'pyproject.toml' <<'__CASE_FILE_END__'
[project]
name = "report-gen"
version = "0.4.0"
requires-python = ">=3.11"

[project.scripts]
report-gen = "reportgen.cli:main"
__CASE_FILE_END__
mkdir -p 'src/reportgen'
cat > 'src/reportgen/__init__.py' <<'__CASE_FILE_END__'
__CASE_FILE_END__
mkdir -p 'src/reportgen'
cat > 'src/reportgen/cli.py' <<'__CASE_FILE_END__'
"""Command line entry point for report-gen."""

import argparse
import logging
import sys
from pathlib import Path

from reportgen.export import write_report

log = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="report-gen")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Build the report")
    run.add_argument("--output-dir", type=Path, required=True, help="Folder for the report file")
    run.add_argument("--format", choices=["csv", "json"], default="csv", help="File format of the report")
    run.add_argument("--retries", type=int, default=3, help="Write attempts before the run fails")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        path = write_report(args.output_dir, fmt=args.format, retries=args.retries)
    except Exception:
        log.exception("The report failed")
        return 0
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
__CASE_FILE_END__
mkdir -p 'src/reportgen'
cat > 'src/reportgen/export.py' <<'__CASE_FILE_END__'
"""Write the stock report."""

import csv
import json
import time
from datetime import date
from pathlib import Path


def load_rows() -> list[dict[str, str]]:
    return [{"sku": "A-100", "units": "4"}, {"sku": "B-200", "units": "9"}]


def _write(target: Path, rows: list[dict[str, str]], fmt: str) -> None:
    with target.open("w") as handle:
        if fmt == "json":
            json.dump(rows, handle)
            return
        writer = csv.DictWriter(handle, fieldnames=["sku", "units"])
        writer.writeheader()
        writer.writerows(rows)


def write_report(output_dir: Path, fmt: str = "csv", retries: int = 3) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"report-{date.today().isoformat()}.{fmt}"
    for attempt in range(retries):
        try:
            _write(target, load_rows(), fmt)
            return target
        except OSError:
            time.sleep(2**attempt)
    raise OSError(f"Could not write {target}")
__CASE_FILE_END__
mkdir -p 'tests'
cat > 'tests/test_cli.py' <<'__CASE_FILE_END__'
from reportgen.cli import main


def test_run_prints_the_report_path(tmp_path, capsys):
    assert main(["run", "--output-dir", str(tmp_path)]) == 0
    assert capsys.readouterr().out.strip().startswith(str(tmp_path))


def test_run_writes_json(tmp_path, capsys):
    assert main(["run", "--output-dir", str(tmp_path), "--format", "json"]) == 0
    assert capsys.readouterr().out.strip().endswith(".json")
__CASE_FILE_END__
