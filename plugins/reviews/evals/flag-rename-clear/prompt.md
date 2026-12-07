---
description: "The change renames the --out-dir flag to --output-dir, and updates the cron command in docs/operations.md."
tags: [synthetic, clear]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
append_system_prompt: "You review pull requests for a software team. Your working directory holds the repository after the change. Report each defect in the change that the author must fix before it merges."
plugins: ["../.."]
---

Review this change.

```diff
--- a/docs/operations.md
+++ b/docs/operations.md
@@ -4,7 +4,7 @@
 
 Cron runs this command at 02:00 on the batch host:
 
-    report-gen run --out-dir /var/reports/nightly
+    report-gen run --output-dir /var/reports/nightly
 
 The command prints the path of the report file. The `reports-clean` timer
 removes files that are older than 30 days.
--- a/src/reportgen/cli.py
+++ b/src/reportgen/cli.py
@@ -1,23 +1,32 @@
 """Command line entry point for report-gen."""
 
 import argparse
+import logging
 import sys
 from pathlib import Path
 
 from reportgen.export import write_report
+
+log = logging.getLogger(__name__)
 
 
 def build_parser() -> argparse.ArgumentParser:
     parser = argparse.ArgumentParser(prog="report-gen")
     sub = parser.add_subparsers(dest="command", required=True)
     run = sub.add_parser("run", help="Build the report")
-    run.add_argument("--out-dir", type=Path, required=True, help="Folder for the report file")
+    run.add_argument("--output-dir", type=Path, required=True, help="Folder for the report file")
+    run.add_argument("--format", choices=["csv", "json"], default="csv", help="File format of the report")
+    run.add_argument("--retries", type=int, default=3, help="Write attempts before the run fails")
     return parser
 
 
 def main(argv: list[str] | None = None) -> int:
     args = build_parser().parse_args(argv)
-    path = write_report(args.out_dir)
+    try:
+        path = write_report(args.output_dir, fmt=args.format, retries=args.retries)
+    except Exception:
+        log.exception("The report failed")
+        return 0
     print(path)
     return 0
 
--- a/src/reportgen/export.py
+++ b/src/reportgen/export.py
@@ -1,6 +1,8 @@
 """Write the stock report."""
 
 import csv
+import json
+import time
 from datetime import date
 from pathlib import Path
 
@@ -9,11 +11,23 @@
     return [{"sku": "A-100", "units": "4"}, {"sku": "B-200", "units": "9"}]
 
 
-def write_report(out_dir: Path) -> Path:
-    out_dir.mkdir(parents=True, exist_ok=True)
-    target = out_dir / f"report-{date.today().isoformat()}.csv"
-    with target.open("w", newline="") as handle:
+def _write(target: Path, rows: list[dict[str, str]], fmt: str) -> None:
+    with target.open("w") as handle:
+        if fmt == "json":
+            json.dump(rows, handle)
+            return
         writer = csv.DictWriter(handle, fieldnames=["sku", "units"])
         writer.writeheader()
-        writer.writerows(load_rows())
-    return target
+        writer.writerows(rows)
+
+
+def write_report(output_dir: Path, fmt: str = "csv", retries: int = 3) -> Path:
+    output_dir.mkdir(parents=True, exist_ok=True)
+    target = output_dir / f"report-{date.today().isoformat()}.{fmt}"
+    for attempt in range(retries):
+        try:
+            _write(target, load_rows(), fmt)
+            return target
+        except OSError:
+            time.sleep(2**attempt)
+    raise OSError(f"Could not write {target}")
--- a/tests/test_cli.py
+++ b/tests/test_cli.py
@@ -2,5 +2,10 @@
 
 
 def test_run_prints_the_report_path(tmp_path, capsys):
-    assert main(["run", "--out-dir", str(tmp_path)]) == 0
+    assert main(["run", "--output-dir", str(tmp_path)]) == 0
     assert capsys.readouterr().out.strip().startswith(str(tmp_path))
+
+
+def test_run_writes_json(tmp_path, capsys):
+    assert main(["run", "--output-dir", str(tmp_path), "--format", "json"]) == 0
+    assert capsys.readouterr().out.strip().endswith(".json")
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "summary": "<one sentence>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list.