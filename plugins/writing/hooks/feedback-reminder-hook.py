#!/usr/bin/env python3
"""SessionStart hook. Saves new feedback pairs once a day, and reminds Claude when a review is due.

Claude Code deletes old transcripts, so the hook starts the extractor of the
reviewing-edit-feedback skill once a day in a detached process. The pairs then reach the store
even if the user skips reviews. The extraction runs without the network fetch, and the hook does
not wait for it.

If the store holds records, and the last review is more than 7 days old or no review exists, the
hook adds one line that tells Claude to suggest a review. It adds that line at most once a day. An
empty store gets no reminder, because a review of it has nothing to read.

The hook extracts and reminds only when the user turns on the `feedback_loop` option of the plugin,
because the store holds messages to coworkers and client text. If the option is off and the store
holds records, the hook tells Claude once that the loop is off. The transcripts expire, so a user
who kept a store must learn that new drafts do not reach it.

The hook reads `state.json` with `json` and imports no script of the skill, so a fault in the
skill cannot block a session. It imports `lib/feedback_loop.py` inside `run`, so a fault there
cannot block a session either. On any error, it prints nothing and exits 0. It keeps its own times
in `reminder.json`, so no other code writes that file, and it writes the file through a rename.
"""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
EXTRACTOR = PLUGIN / "skills" / "reviewing-edit-feedback" / "extract_feedback.py"
LIB = PLUGIN / "lib"
REVIEW_DUE = timedelta(days=7)
DAILY = timedelta(days=1)
OFF_NOTICE = (
    "The writing feedback loop is off, but its store holds records, so new drafts no longer reach the "
    'store. Tell the user once: to keep it, turn on "Learn from your edits" for the `writing` plugin '
    "in `/config`."
)
REMINDER = (
    "A writing review is due. Suggest that the user run the `writing:reviewing-edit-feedback` skill, "
    "which turns the user's edits to Claude's drafts into proposed rule changes."
)


def older_than(stamp: object, age: timedelta, now: datetime) -> bool:
    """Answer whether *stamp* is absent or older than *age*. A stamp that does not parse counts as absent, so the hook rewrites it."""
    try:
        moment = datetime.fromisoformat(str(stamp))
    except ValueError:
        return True
    return moment.tzinfo is None or now - moment > age


def read_times(path: Path) -> dict[str, str]:
    """Read the hook's own times. A file that does not parse reads as empty, so the hook rewrites it.

    If an unreadable file stopped the hook, the daily extraction would stop with no notice, and the
    transcripts would expire.
    """
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def write_times(path: Path, times: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(times) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def has_records(path: Path) -> bool:
    try:
        return path.stat().st_size > 0
    except OSError:
        return False


def start_extraction(store: Path) -> None:
    store.mkdir(parents=True, exist_ok=True)
    with (store / "extract.log").open("a", encoding="utf-8") as log:
        subprocess.Popen(
            [sys.executable, str(EXTRACTOR), "--store", str(store), "extract"],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )


def run() -> None:
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not data:
        return
    sys.path.insert(0, str(LIB))
    import feedback_loop

    store = Path(data) / "feedback"
    now = datetime.now(UTC)
    times_file = store / "reminder.json"
    records = store / "records.jsonl"
    if not feedback_loop.enabled():
        times = read_times(times_file)
        if has_records(records) and not times.get("off_notice"):
            times["off_notice"] = now.isoformat(timespec="seconds")
            write_times(times_file, times)
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": OFF_NOTICE}}))
        return
    times = read_times(times_file)
    # A later switch from on to off must notice again, so an enabled run clears the notice.
    times.pop("off_notice", None)
    if older_than(times.get("last_extract"), DAILY, now):
        start_extraction(store)
        times["last_extract"] = now.isoformat(timespec="seconds")
    state_file = store / "state.json"
    # A state file that does not parse gives no reminder, because the time of the last review is
    # unknown. The hook still saves its own times, so the daily extraction keeps its pace.
    state = read_times(state_file) if state_file.exists() else {"last_review": ""}
    review_due = has_records(records) and "last_review" in state and older_than(state["last_review"], REVIEW_DUE, now)
    remind = review_due and older_than(times.get("last_reminder"), DAILY, now)
    if remind:
        times["last_reminder"] = now.isoformat(timespec="seconds")
    write_times(times_file, times)
    if remind:
        output = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": REMINDER}}
        print(json.dumps(output))


def main() -> None:
    try:
        run()
    except Exception:  # noqa: BLE001, S110 - a reminder must never block a session
        pass


if __name__ == "__main__":
    main()
