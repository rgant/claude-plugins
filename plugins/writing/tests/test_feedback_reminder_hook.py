#!/usr/bin/env python3
"""Regression harness for feedback-reminder-hook.py, the SessionStart hook of the feedback loop."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "hooks" / "feedback-reminder-hook.py"

SKILL = "writing:reviewing-edit-feedback"
OPTION = "CLAUDE_PLUGIN_OPTION_FEEDBACK_LOOP"
# The off notice names the option as `/config` shows it, so the test reads the title from the manifest.
TITLE = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["userConfig"]["feedback_loop"]["title"]


def stamp(days_ago: float) -> str:
    return (datetime.now(UTC) - timedelta(days=days_ago)).isoformat(timespec="seconds")


def run(folder: Path, *, data: bool = True, loop: str | None = "true") -> subprocess.CompletedProcess[str]:
    """Run the hook. *loop* is the value of the `feedback_loop` option, and None leaves it unset."""
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(folder / "config"))
    env.pop("CLAUDE_PLUGIN_DATA", None)
    env.pop(OPTION, None)
    if loop is not None:
        env[OPTION] = loop
    if data:
        env["CLAUDE_PLUGIN_DATA"] = str(folder / "data")
    payload = json.dumps({"hook_event_name": "SessionStart", "source": "startup"})
    return subprocess.run([sys.executable, str(HOOK)], input=payload, capture_output=True, text=True, env=env, timeout=30)


def wait_for_extraction(folder: Path) -> None:
    """Wait for the detached extractor to end, because it can write to *folder* after the hook returns.

    Its command line holds the path of the store, and no other process names this temporary folder.
    """
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        found = subprocess.run(["pgrep", "-f", re.escape(str(folder / "data"))], capture_output=True, text=True, check=False)
        if found.returncode == 1:
            return
        if found.returncode != 0:
            raise RuntimeError(f"pgrep exits {found.returncode}: {found.stderr}")
        time.sleep(0.05)
    raise TimeoutError("the extractor still runs after 30 seconds")


def store(folder: Path) -> Path:
    path = folder / "data" / "feedback"
    path.mkdir(parents=True, exist_ok=True)
    return path


def seed(folder: Path, *, last_review: str | None, extracted: bool = True, records: bool = True) -> None:
    """Write the state files. A recent extraction time keeps the hook from starting an extraction."""
    if records:
        (store(folder) / "records.jsonl").write_text('{"id": "r1"}\n', encoding="utf-8")
    if last_review is not None:
        (store(folder) / "state.json").write_text(json.dumps({"last_review": last_review}), encoding="utf-8")
    if extracted:
        (store(folder) / "reminder.json").write_text(json.dumps({"last_extract": stamp(0)}), encoding="utf-8")


def reminds(proc: subprocess.CompletedProcess[str]) -> bool:
    if proc.returncode != 0 or not proc.stdout.strip():
        return False
    payload = json.loads(proc.stdout)["hookSpecificOutput"]
    return payload["hookEventName"] == "SessionStart" and SKILL in payload["additionalContext"]


def quiet(proc: subprocess.CompletedProcess[str]) -> bool:
    return proc.returncode == 0 and not proc.stdout.strip() and not proc.stderr.strip()


def recent_review_is_quiet(folder: Path) -> bool:
    seed(folder, last_review=stamp(2))
    return quiet(run(folder))


def old_review_reminds(folder: Path) -> bool:
    seed(folder, last_review=stamp(8))
    return reminds(run(folder))


def absent_state_reminds(folder: Path) -> bool:
    seed(folder, last_review=None)
    return reminds(run(folder))


def once_a_day(folder: Path) -> bool:
    seed(folder, last_review=stamp(8))
    return reminds(run(folder)) and quiet(run(folder))


def daily_extraction(folder: Path) -> bool:
    session = folder / "config" / "projects" / "proj" / "s1.jsonl"
    session.parent.mkdir(parents=True)
    lines = [
        {
            "type": "assistant",
            "sessionId": "s1",
            "uuid": "a1",
            "timestamp": "2026-11-01T10:00:00Z",
            "cwd": "/w",
            "message": {"content": [{"type": "text", "text": "The parser reads the manifest."}]},
        },
        {
            "type": "user",
            "sessionId": "s1",
            "uuid": "b1",
            "timestamp": "2026-11-01T10:01:00Z",
            "cwd": "/w",
            "message": {"content": "SENT> The parser reads the manifest first."},
        },
    ]
    session.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    seed(folder, last_review=stamp(2), extracted=False, records=False)
    records = store(folder) / "records.jsonl"
    for _ in range(2):
        run(folder)
        wait_for_extraction(folder)
    log = (store(folder) / "extract.log").read_text(encoding="utf-8")
    # The first run stores the pair. A second extraction on the same day would log `added 0`.
    return records.exists() and "added 1\n" in log and log.count("added ") == 1


def unreadable_state_is_quiet(folder: Path) -> bool:
    seed(folder, last_review=None)
    (store(folder) / "state.json").write_text("not json", encoding="utf-8")
    return quiet(run(folder))


def corrupt_times_recover(folder: Path) -> bool:
    seed(folder, last_review=stamp(8), extracted=False)
    (store(folder) / "reminder.json").write_text("not json", encoding="utf-8")
    first = run(folder)
    times = json.loads((store(folder) / "reminder.json").read_text(encoding="utf-8"))
    return reminds(first) and bool(times.get("last_extract"))


def no_data_directory_is_quiet(folder: Path) -> bool:
    return quiet(run(folder, data=False))


def corrupt_state_saves_the_extraction_time(folder: Path) -> bool:
    seed(folder, last_review=None, extracted=False)
    (store(folder) / "state.json").write_text("[1", encoding="utf-8")
    first = run(folder)
    times = json.loads((store(folder) / "reminder.json").read_text(encoding="utf-8"))
    return quiet(first) and bool(times.get("last_extract"))


def bad_timestamp_recovers(folder: Path) -> bool:
    seed(folder, last_review=stamp(2), extracted=False)
    (store(folder) / "reminder.json").write_text(json.dumps({"last_extract": "garbage"}), encoding="utf-8")
    run(folder)
    times = json.loads((store(folder) / "reminder.json").read_text(encoding="utf-8"))
    return times.get("last_extract") not in {None, "garbage"}


def unset_option_stores_nothing(folder: Path) -> bool:
    seed(folder, last_review=stamp(8), extracted=False, records=False)
    proc = run(folder, loop=None)
    feedback = store(folder)
    return quiet(proc) and not (feedback / "reminder.json").exists() and not (feedback / "extract.log").exists()


def mixed_case_option_reminds(folder: Path) -> bool:
    seed(folder, last_review=stamp(8))
    return reminds(run(folder, loop=" True "))


def empty_store_is_quiet(folder: Path) -> bool:
    seed(folder, last_review=None, records=False)
    return quiet(run(folder))


def off_with_a_store_notices_once(folder: Path) -> bool:
    seed(folder, last_review=stamp(8), extracted=False)
    first = run(folder, loop="false")
    second = run(folder, loop="false")
    notice = first.returncode == 0 and TITLE in json.loads(first.stdout)["hookSpecificOutput"]["additionalContext"]
    return notice and quiet(second) and not (store(folder) / "extract.log").exists()


def empty_records_file_is_quiet(folder: Path) -> bool:
    seed(folder, last_review=None, records=False)
    (store(folder) / "records.jsonl").write_text("", encoding="utf-8")
    return quiet(run(folder)) and quiet(run(folder, loop="false"))


def off_again_notices_again(folder: Path) -> bool:
    seed(folder, last_review=stamp(2))
    first = run(folder, loop="false")
    run(folder, loop="true")
    again = run(folder, loop="false")
    return not quiet(first) and TITLE in again.stdout


def off_without_a_store_is_quiet(folder: Path) -> bool:
    return quiet(run(folder, loop="false")) and not (folder / "data" / "feedback").exists()


CASES: list[tuple[str, Callable[[Path], bool]]] = [
    ("corrupt state saves the extraction time", corrupt_state_saves_the_extraction_time),
    ("bad timestamp recovers", bad_timestamp_recovers),
    ("recent review is quiet", recent_review_is_quiet),
    ("old review reminds", old_review_reminds),
    ("absent state reminds", absent_state_reminds),
    ("once a day", once_a_day),
    ("daily extraction", daily_extraction),
    ("unreadable state is quiet", unreadable_state_is_quiet),
    ("corrupt times recover", corrupt_times_recover),
    ("no data directory is quiet", no_data_directory_is_quiet),
    ("unset option stores nothing", unset_option_stores_nothing),
    ("mixed case option reminds", mixed_case_option_reminds),
    ("empty store is quiet", empty_store_is_quiet),
    ("empty records file is quiet", empty_records_file_is_quiet),
    ("off with a store notices once", off_with_a_store_notices_once),
    ("off again notices again", off_again_notices_again),
    ("off without a store is quiet", off_without_a_store_is_quiet),
]


def main() -> None:
    failures = 0
    for name, case in CASES:
        with tempfile.TemporaryDirectory() as folder:
            try:
                try:
                    ok = case(Path(folder))
                finally:
                    wait_for_extraction(Path(folder))
            except Exception as error:  # noqa: BLE001 - a crash in one case is a failure of that case
                print(f"     {type(error).__name__}: {error}")
                ok = False
        print(f"{'ok ' if ok else 'FAIL'} {name}")
        failures += not ok
    print("ALL PASS" if not failures else f"FAILURES: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
