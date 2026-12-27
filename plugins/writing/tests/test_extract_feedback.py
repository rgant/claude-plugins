#!/usr/bin/env python3
"""Regression harness for extract_feedback.py of the reviewing-edit-feedback skill.

Each case writes synthetic transcripts to a temporary directory. No real transcript enters the
repository.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "skills" / "reviewing-edit-feedback"))
import extract_feedback  # noqa: E402
from feedback_store import Store  # noqa: E402


class Session:
    """Build the records of one synthetic session."""

    def __init__(self, folder: Path, session: str = "s1", day: str = "2026-11-01") -> None:
        self.folder = folder
        self.session = session
        self.day = day
        self.lines: list[dict[str, object]] = []

    def _base(self, kind: str) -> dict[str, object]:
        number = len(self.lines)
        return {
            "type": kind,
            "sessionId": self.session,
            "uuid": f"{self.session}-u{number}",
            "timestamp": f"{self.day}T10:{number:02d}:00Z",
            "cwd": str(self.folder / "repo"),
        }

    def user(self, text: str, **extra: object) -> Session:
        self.lines.append({**self._base("user"), "message": {"role": "user", "content": text}, **extra})
        return self

    def assistant(self, text: str) -> Session:
        content = [{"type": "text", "text": text}]
        self.lines.append({**self._base("assistant"), "message": {"role": "assistant", "content": content}})
        return self

    def tool(self, name: str, tool_input: dict[str, object], result: str | list[dict[str, str]], *, error: bool = False) -> Session:
        """Add a tool call and its result, linked by the call ID. A real result holds a string or a list of text blocks."""
        call_id = f"call{len(self.lines)}"
        call = {"type": "tool_use", "id": call_id, "name": name, "input": tool_input}
        self.lines.append({**self._base("assistant"), "message": {"role": "assistant", "content": [call]}})
        block: dict[str, object] = {"type": "tool_result", "tool_use_id": call_id, "content": result}
        if error:
            block["is_error"] = True
        self.lines.append({**self._base("user"), "message": {"role": "user", "content": [block]}})
        return self

    def bash(self, command: str, result: str | list[dict[str, str]], *, error: bool = False) -> Session:
        return self.tool("Bash", {"command": command, "description": "x"}, result, error=error)

    def raw(self, line: str) -> Session:
        self.lines.append({"raw": line})
        return self

    def write(self, path: Path | None = None) -> Path:
        target = path or self.folder / "projects" / "proj" / f"{self.session}.jsonl"
        target.parent.mkdir(parents=True, exist_ok=True)
        text = "".join((str(line["raw"]) if "raw" in line else json.dumps(line)) + "\n" for line in self.lines)
        target.write_text(text, encoding="utf-8")
        return target


def run(folder: Path, *args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = extract_feedback.main(["--projects", str(folder / "projects"), "--store", str(folder / "store"), *args])
    return code, out.getvalue()


def records(folder: Path) -> list[extract_feedback.Record]:
    return Store(folder / "store").records()


# A draft and the text that the user sent for it. The two must be alike, because a final that is
# not like its draft gives no record.
DRAFT = "The parser reads the manifest."
SENT_TEXT = "The parser reads the manifest first."


def draft_inside_a_quote(folder: Path) -> bool:
    reply = f"Here is the draft.\n\n> {DRAFT}\n>\n> It runs at startup.\n\nI added a note to the file."
    Session(folder).assistant(reply).user(f"SENT> {SENT_TEXT}\n\nIt runs at startup.").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == f"{DRAFT}\n\nIt runs at startup."


def draft_inside_a_fence(folder: Path) -> bool:
    reply = f"Here is the draft:\n\n```\n{DRAFT}\n```\n\nI left out the mention."
    Session(folder).assistant(reply).user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == DRAFT


def paste_back_line_leaves_the_draft(folder: Path) -> bool:
    line = "Paste the sent version after SENT> so the writing review can learn."
    session = Session(folder).assistant(f"{DRAFT}\n\n*{line}*\n").user(f"SENT> {DRAFT}")
    session.assistant(f"{DRAFT}\n\n{line}").user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    # The unchanged send gives no record.
    return [(record.draft, record.final) for record in records(folder)] == [(DRAFT, SENT_TEXT)]


def paste_back_line_leaves_a_quoted_draft(folder: Path) -> bool:
    line = "Paste the sent version after SENT> so the writing review can learn."
    quoted = f"Here is the draft.\n\n> {DRAFT}\n>\n> {line}\n\nI left out the date."
    fenced = f"Here is the draft.\n\n```\n{DRAFT}\n\n{line}\n```\n\nI left out the date."
    Session(folder).assistant(quoted).user(f"SENT> {SENT_TEXT}").assistant(fenced).user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    return [record.draft for record in records(folder)] == [DRAFT, DRAFT]


def quoted_text_of_the_user_is_not_a_draft(folder: Path) -> bool:
    session = Session(folder).user(f"Is this clear?\n\n{DRAFT}").assistant(f"Yes:\n\n> {DRAFT}\n\nSend it.")
    session.user(f"SENT> {SENT_TEXT}").write()
    _, out = run(folder, "extract")
    return records(folder) == [] and out == "skipped: the SENT> text in s1 is not like a reply before it (similarity 0.00)\nadded 0\n"


def revision_after_a_quote_of_the_user_is_the_draft(folder: Path) -> bool:
    """The user reverts the revision, so the sent text is most like the quote of the first text."""
    revision = "The parser loads the manifest at startup."
    session = Session(folder).user(f"Improve this:\n\n{DRAFT}")
    session.assistant(f"You wrote:\n\n> {DRAFT}\n\nTry this:\n\n```\n{revision}\n```")
    session.user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    return [(record.draft, record.final) for record in records(folder)] == [(revision, SENT_TEXT)]


def prose_revision_after_a_quote_of_the_user_is_the_draft(folder: Path) -> bool:
    session = Session(folder).user("Improve this:\n\nThe parser loads a file.")
    session.assistant(f"> The parser loads a file.\n\n{DRAFT}").user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    return [record.draft for record in records(folder)] == [DRAFT]


def draft_that_only_cuts_text_is_a_draft(folder: Path) -> bool:
    session = Session(folder).user(f"Cut the last sentence.\n\n{DRAFT} It runs at startup.")
    session.assistant(f"Here it is:\n\n```\n{DRAFT}\n```").user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    return [record.draft for record in records(folder)] == [DRAFT]


def quote_inside_a_fenced_draft_stays(folder: Path) -> bool:
    draft = f"> When does it run?\n\n{DRAFT}"
    session = Session(folder).user("Answer this:\n\nWhen does it run?").assistant(f"Here it is:\n\n```\n{draft}\n```")
    session.user(f"SENT> > When does it run?\n\n{SENT_TEXT}").write()
    run(folder, "extract")
    return [record.draft for record in records(folder)] == [draft]


def unlike_final_is_reported(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user("SENT> Sounds good, book a call for Tuesday.").write()
    _, out = run(folder, "extract")
    return records(folder) == [] and out == "skipped: the SENT> text in s1 is not like a reply before it (similarity 0.00)\nadded 0\n"


def pair_from_a_pasted_final(folder: Path) -> bool:
    Session(folder).assistant("Short first draft.").user("Make it shorter.").assistant("Short draft.").user(
        "SENT> Short sent text."
    ).write()
    run(folder, "extract")
    found = records(folder)
    return (
        len(found) == 1
        and found[0].draft == "Short draft."
        and found[0].final == "Short sent text."
        and found[0].requests == ["Make it shorter."]
        and found[0].kind == "message"
    )


def unrelated_reply_between(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user("Unrelated question?").assistant("Unrelated answer.").user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == DRAFT


def final_inside_a_paste_wrapper(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user(f'<pasted_content id="ab12">\nSENT> {SENT_TEXT}\n</pasted_content id="ab12">').write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].final == SENT_TEXT


def talk_about_the_prefix_is_not_a_final(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user("Good idea. Use SENT> as the prefix.").write()
    run(folder, "extract")
    return records(folder) == []


def final_with_no_reply_before_it(folder: Path) -> bool:
    Session(folder).user(f"SENT> {SENT_TEXT}").write()
    _, out = run(folder, "extract")
    return records(folder) == [] and out == "skipped: the SENT> text in s1 is not like a reply before it (similarity 0.00)\nadded 0\n"


def closest_reply_is_the_draft(folder: Path) -> bool:
    session = Session(folder).assistant(DRAFT).user("Name the file.").assistant("The parser reads one file at startup.")
    session.user("Go back to the first one.").user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == DRAFT and found[0].requests == ["Name the file.", "Go back to the first one."]


def later_of_two_equal_replies_is_the_draft(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user("Again.").assistant(DRAFT).user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    return [record.id for record in records(folder)] == ["s1:s1-u2"]


def draft_before_the_previous_final_is_out(folder: Path) -> bool:
    session = Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}").assistant("Noted.")
    session.user(f"SENT> {SENT_TEXT} Then it stops.").write()
    _, out = run(folder, "extract")
    return len(records(folder)) == 1 and out == "skipped: the SENT> text in s1 is not like a reply before it (similarity 0.00)\nadded 1\n"


def unchanged_final(folder: Path) -> bool:
    Session(folder).assistant("Same   text.").user("SENT> Same text.").write()
    run(folder, "extract")
    return records(folder) == []


def meta_record_is_not_a_request(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user("Caveat text.", isMeta=True).user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].requests == []


def unknown_record_type(folder: Path) -> bool:
    session = Session(folder).assistant(DRAFT).raw('{"type": "mode", "mode": "x"}').raw("not json")
    session.user(f"SENT> {SENT_TEXT}").write()
    code, _ = run(folder, "extract")
    return code == 0 and len(records(folder)) == 1


def subagent_transcript_skipped(folder: Path) -> bool:
    session = Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}")
    session.write(folder / "projects" / "proj" / "s1" / "subagents" / "agent-a.jsonl")
    run(folder, "extract")
    return records(folder) == []


def unreadable_file(folder: Path) -> bool:
    path = Session(folder).assistant("Reply.").write()
    path.chmod(0)
    try:
        code, out = run(folder, "extract")
    finally:
        path.chmod(0o600)
    return code == 0 and str(path) in out


def second_run_adds_nothing(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}").write()
    _, first = run(folder, "extract")
    _, second = run(folder, "extract")
    return "added 1" in first and "added 0" in second


def pending_lists_unclassified(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    _, out = run(folder, "pending")
    lines = [json.loads(line) for line in out.splitlines()]
    return len(lines) == 1 and lines[0]["final"] == SENT_TEXT


def classify_then_labels(folder: Path) -> bool:
    session = Session(folder).assistant("The first note.").user("SENT> The first note, sent.")
    session.assistant("The second note.").user("SENT> The second note, sent.").write()
    run(folder, "extract")
    for record in records(folder):
        run(folder, "classify", record.id, "wrong-rule", "drop-hedges")
    _, out = run(folder, "labels")
    return "drop-hedges" in out and "wrong-rule 2" in out


def done_writes_the_state(folder: Path) -> bool:
    run(folder, "done")
    state = json.loads((folder / "store" / "state.json").read_text(encoding="utf-8"))
    return bool(state.get("last_review"))


def done_refuses_while_pending(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    code, out = run(folder, "done")
    return code == 1 and "pending" in out and not (folder / "store" / "state.json").exists()


def projects_dir_follows_config(folder: Path) -> bool:
    saved = os.environ.get("CLAUDE_CONFIG_DIR")
    os.environ["CLAUDE_CONFIG_DIR"] = str(folder / "config")
    try:
        return extract_feedback.projects_dir() == folder / "config" / "projects"
    finally:
        if saved is None:
            os.environ.pop("CLAUDE_CONFIG_DIR")
        else:
            os.environ["CLAUDE_CONFIG_DIR"] = saved


PR_URL = "https://github.com/o/r/pull/7"


def pr_create(body: str) -> str:
    return f"gh pr create --title t --body \"$(cat <<'EOF'\n{body}\nEOF\n)\""


def pr_create_pair(folder: Path) -> bool:
    Session(folder).bash(pr_create("The parser reads the manifest first."), f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return (
        len(found) == 1
        and found[0].kind == "pr"
        and found[0].target == PR_URL
        and found[0].draft == "The parser reads the manifest first."
        and found[0].final == ""
    )


def body_file_from_an_earlier_write(folder: Path) -> bool:
    body = folder / "body.md"
    session = Session(folder).tool("Write", {"file_path": str(body), "content": "Written body."}, "ok")
    session.bash(f"gh pr create --title t --body-file {body}", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Written body."


def body_file_with_no_write(folder: Path) -> bool:
    Session(folder).bash(f"gh pr create --title t --body-file {folder / 'gone.md'}", f"{PR_URL}\n").write()
    _, out = run(folder, "extract")
    return records(folder) == [] and "gone.md" in out


def body_file_through_a_shell_variable(folder: Path) -> bool:
    body = folder / "body.md"
    session = Session(folder).tool("Write", {"file_path": str(body), "content": "Written body."}, "ok")
    session.bash(f"D={folder}; gh pr create --title t --body-file $D/body.md", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Written body."


def label_edit_is_not_a_draft(folder: Path) -> bool:
    Session(folder).bash("gh pr edit 7 --add-label bug", f"{PR_URL}\n").write()
    _, out = run(folder, "extract")
    return records(folder) == [] and "skipped" not in out


def denied_call_skipped(folder: Path) -> bool:
    Session(folder).bash(pr_create("Body."), "STE check denied the body.", error=True).write()
    run(folder, "extract")
    return records(folder) == []


def failed_call_with_a_url_skipped(folder: Path) -> bool:
    """A failed call can still print the PR URL, so only `is_error` marks it as failed."""
    Session(folder).bash(pr_create("Body."), f"{PR_URL}\nwarning: the label was not found\n", error=True).write()
    run(folder, "extract")
    return records(folder) == []


def list_result_pair(folder: Path) -> bool:
    """Claude Code can store a tool result as a list of text blocks, not a string."""
    Session(folder).bash(pr_create("The parser reads the manifest first."), [{"type": "text", "text": f"{PR_URL}\n"}]).write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].target == PR_URL


def comment_skipped(folder: Path) -> bool:
    Session(folder).bash('gh pr comment 7 --body "A comment."', f"{PR_URL}#issuecomment-1\n").write()
    run(folder, "extract")
    return records(folder) == []


def first_draft_wins(folder: Path) -> bool:
    session = Session(folder).bash(pr_create("First body."), f"{PR_URL}\n").user("Name the parser.")
    session.bash("gh pr edit 7 --body \"$(cat <<'EOF'\nSecond body.\nEOF\n)\"", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "First body." and found[0].requests == ["Name the parser."]


def fetch(folder: Path, output: str | Exception) -> list[str]:
    def runner(command: list[str], cwd: str | None) -> str:
        if isinstance(output, Exception):
            raise output
        return output

    store = Store(folder / "store")
    return extract_feedback.fetch_finals(store, runner)


def open_pr_waits(folder: Path) -> bool:
    Session(folder).bash(pr_create("Body."), f"{PR_URL}\n").write()
    run(folder, "extract")
    fetch(folder, json.dumps({"body": "Edited body.", "state": "OPEN"}))
    return records(folder)[0].final == ""


def merged_pr_fills(folder: Path) -> bool:
    Session(folder).bash(pr_create("Body."), f"{PR_URL}\n").write()
    run(folder, "extract")
    fetch(folder, json.dumps({"body": "Edited body.", "state": "MERGED"}))
    return records(folder)[0].final == "Edited body."


def fetch_failure_gives_the_reason(folder: Path) -> bool:
    Session(folder).bash(pr_create("Body."), f"{PR_URL}\n").write()
    run(folder, "extract")
    error = subprocess.CalledProcessError(1, ["gh"], stderr="usage\nExport TOKEN in this shell.\n")
    return fetch(folder, error) == [f"fetch failed for {PR_URL}: Export TOKEN in this shell."]


def fetch_failure(folder: Path) -> bool:
    Session(folder).bash(pr_create("Body."), f"{PR_URL}\n").write()
    run(folder, "extract")
    lines = fetch(folder, subprocess.CalledProcessError(1, ["gh"]))
    return len(lines) == 1 and records(folder)[0].final == ""


def body_file_edited_after_a_denied_call(folder: Path) -> bool:
    body = folder / "body.md"
    session = Session(folder).tool("Write", {"file_path": str(body), "content": "Robust body."}, "ok")
    session.bash(f"gh pr create --title t --body-file {body}", "STE check denied the body.", error=True)
    edit = {"file_path": str(body), "old_string": "Robust body.", "new_string": "Plain body.", "replace_all": False}
    session.tool("Edit", edit, "ok")
    session.bash(f"gh pr create --title t --body-file {body}", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Plain body."


def first_draft_by_time_across_transcripts(folder: Path) -> bool:
    edit = "gh pr edit 7 --body \"$(cat <<'EOF'\nSecond body.\nEOF\n)\""
    Session(folder, "a-later", day="2026-11-05").bash(edit, f"{PR_URL}\n").write()
    Session(folder, "b-earlier", day="2026-11-01").bash(pr_create("First body."), f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "First body."


def record_with_a_tool_field_is_read(folder: Path) -> bool:
    """A stored record can carry the field `tool`. A reader that refused it would lose the record."""
    Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}").write()
    run(folder, "extract")
    path = folder / "store" / "records.jsonl"
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | {"tool": ""}) + "\n", encoding="utf-8")
    return [record.final for record in records(folder)] == [SENT_TEXT]


def torn_last_line_is_skipped(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}").write()
    (folder / "store").mkdir(parents=True)
    (folder / "store" / "records.jsonl").write_text('{"id": "torn', encoding="utf-8")
    code, _ = run(folder, "extract")
    pending_code, out = run(folder, "pending")
    return code == 0 and pending_code == 0 and len(out.splitlines()) == 1


def harness_records_are_not_requests(folder: Path) -> bool:
    session = Session(folder).bash(pr_create("First body."), f"{PR_URL}\n")
    session.user("Summary of the earlier conversation.", isCompactSummary=True)
    session.user("<command-name>/compact</command-name>")
    session.user("<local-command-stdout>done</local-command-stdout>")
    session.user("<system-reminder>note</system-reminder>")
    session.user("<task-notification>done</task-notification>")
    session.user("Name the parser.")
    session.bash("gh pr edit 7 --body \"$(cat <<'EOF'\nSecond body.\nEOF\n)\"", f"{PR_URL}\n").write()
    run(folder, "extract")
    return records(folder)[0].requests == ["Name the parser."]


def invalid_utf8_transcript_is_reported(folder: Path) -> bool:
    Session(folder).assistant(DRAFT).user(f"SENT> {SENT_TEXT}").write()
    bad = folder / "projects" / "proj" / "a-bad.jsonl"
    bad.write_bytes(b"\xff\xfe not text\n")
    code, out = run(folder, "extract")
    return code == 0 and str(bad) in out and len(records(folder)) == 1


def body_of_another_statement_is_not_a_draft(folder: Path) -> bool:
    review = folder / "review.md"
    session = Session(folder).tool("Write", {"file_path": str(review), "content": "Approved."}, "ok")
    session.bash(f"gh pr review 7 --approve --body-file {review} && gh pr edit 7 --add-label bug", f"{PR_URL}\n").write()
    _, out = run(folder, "extract")
    return records(folder) == [] and "skipped" not in out


def body_file_from_a_cat_heredoc(folder: Path) -> bool:
    session = Session(folder).bash(f"S={folder}; cat > $S/body.md <<'EOF'\nHeredoc body.\nEOF", "")
    session.bash(f"gh pr create --title t --body-file {folder / 'body.md'}", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Heredoc body."


def body_file_written_in_the_same_command(folder: Path) -> bool:
    command = f"cd {folder} && cat <<'EOF' > body.md\nSame command body.\nEOF\ngh pr create --title t --body-file body.md"
    Session(folder).bash(command, f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Same command body."


def body_file_from_a_copy(folder: Path) -> bool:
    session = Session(folder).tool("Write", {"file_path": str(folder / "a.md"), "content": "Copied body."}, "ok")
    session.bash(f"cd {folder}; cp a.md b.md", "")
    session.bash(f"gh pr create --title t --body-file {folder / 'b.md'}", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Copied body."


def body_file_changed_in_place_is_skipped(folder: Path) -> bool:
    body = folder / "body.md"
    session = Session(folder).tool("Write", {"file_path": str(body), "content": "Stale body."}, "ok")
    session.bash(f"sed -i '' 's/Stale/Fresh/' {body}", "")
    session.bash(f"gh pr create --title t --body-file {body}", f"{PR_URL}\n").write()
    _, out = run(folder, "extract")
    return records(folder) == [] and "no body that the transcript holds" in out


def apostrophe_in_a_comment_opens_no_quote(folder: Path) -> bool:
    body = folder / "b.md"
    command = f"# it's a note\ncat > {body} <<'EOF'\nCommented body.\nEOF\ngh pr create --title t --body-file {body}"
    Session(folder).bash(command, f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Commented body."


def heredoc_piped_into_the_publisher(folder: Path) -> bool:
    Session(folder).bash("cat <<'EOF' | gh pr create --title t --body-file -\nPiped body.\nEOF", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Piped body."


def heredoc_piped_into_tee(folder: Path) -> bool:
    body = folder / "b.md"
    session = Session(folder).bash(f"cat <<'EOF' | tee {body} > /dev/null\nTee body.\nEOF", "")
    session.bash(f"gh pr create --title t --body-file {body}", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Tee body."


def cd_into_a_quoted_path_with_a_space(folder: Path) -> bool:
    command = f"cd \"{folder}/My Docs\" && cat > b.md <<'EOF'\nSpaced body.\nEOF"
    session = Session(folder).bash(command, "")
    session.bash(f"gh pr create --title t --body-file '{folder}/My Docs/b.md'", f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Spaced body."


def skip_prints_once(folder: Path) -> bool:
    Session(folder).bash(f"gh pr create --title t --body-file {folder / 'gone.md'}", f"{PR_URL}\n").write()
    _, first = run(folder, "extract")
    run(folder, "done")
    _, second = run(folder, "extract")
    return "gone.md" in first and "gone.md" not in second


def jira_link_lines_leave_the_final(folder: Path) -> bool:
    Session(folder).bash(pr_create("Body for [PROJ-1]."), f"{PR_URL}\n").write()
    run(folder, "extract")
    edited = "Body for [PROJ-1].\n\n[PROJ-1]: https://example.atlassian.net/browse/PROJ-1?atlOrigin=abc"
    fetch(folder, json.dumps({"body": edited, "state": "MERGED"}))
    return records(folder)[0].final == "Body for [PROJ-1]."


def short_flag_inside_an_option_value(folder: Path) -> bool:
    command = 'gh pr create --head my-b "x" --title t --body "Real body."'
    Session(folder).bash(command, f"{PR_URL}\n").write()
    run(folder, "extract")
    found = records(folder)
    return len(found) == 1 and found[0].draft == "Real body."


CASES: list[tuple[str, Callable[[Path], bool]]] = [
    ("draft inside a quote", draft_inside_a_quote),
    ("draft inside a fence", draft_inside_a_fence),
    ("paste-back line leaves the draft", paste_back_line_leaves_the_draft),
    ("paste-back line leaves a quoted draft", paste_back_line_leaves_a_quoted_draft),
    ("quoted text of the user is not a draft", quoted_text_of_the_user_is_not_a_draft),
    ("revision after a quote of the user is the draft", revision_after_a_quote_of_the_user_is_the_draft),
    ("prose revision after a quote of the user is the draft", prose_revision_after_a_quote_of_the_user_is_the_draft),
    ("draft that only cuts text is a draft", draft_that_only_cuts_text_is_a_draft),
    ("quote inside a fenced draft stays", quote_inside_a_fenced_draft_stays),
    ("unlike final is reported", unlike_final_is_reported),
    ("body of another statement is not a draft", body_of_another_statement_is_not_a_draft),
    ("body file from a cat heredoc", body_file_from_a_cat_heredoc),
    ("body file written in the same command", body_file_written_in_the_same_command),
    ("body file from a copy", body_file_from_a_copy),
    ("body file changed in place is skipped", body_file_changed_in_place_is_skipped),
    ("jira link lines leave the final", jira_link_lines_leave_the_final),
    ("apostrophe in a comment opens no quote", apostrophe_in_a_comment_opens_no_quote),
    ("heredoc piped into the publisher", heredoc_piped_into_the_publisher),
    ("heredoc piped into tee", heredoc_piped_into_tee),
    ("cd into a quoted path with a space", cd_into_a_quoted_path_with_a_space),
    ("skip prints once", skip_prints_once),
    ("invalid utf-8 transcript is reported", invalid_utf8_transcript_is_reported),
    ("short flag inside an option value", short_flag_inside_an_option_value),
    ("body file edited after a denied call", body_file_edited_after_a_denied_call),
    ("first draft by time across transcripts", first_draft_by_time_across_transcripts),
    ("record with a tool field is read", record_with_a_tool_field_is_read),
    ("torn last line is skipped", torn_last_line_is_skipped),
    ("harness records are not requests", harness_records_are_not_requests),
    ("pr create pair", pr_create_pair),
    ("body file from an earlier write", body_file_from_an_earlier_write),
    ("body file with no write", body_file_with_no_write),
    ("body file through a shell variable", body_file_through_a_shell_variable),
    ("label edit is not a draft", label_edit_is_not_a_draft),
    ("denied call skipped", denied_call_skipped),
    ("failed call with a URL skipped", failed_call_with_a_url_skipped),
    ("list result pair", list_result_pair),
    ("comment skipped", comment_skipped),
    ("first draft wins", first_draft_wins),
    ("open pr waits", open_pr_waits),
    ("merged pr fills", merged_pr_fills),
    ("fetch failure gives the reason", fetch_failure_gives_the_reason),
    ("fetch failure", fetch_failure),
    ("pair from a pasted final", pair_from_a_pasted_final),
    ("unrelated reply between", unrelated_reply_between),
    ("final inside a paste wrapper", final_inside_a_paste_wrapper),
    ("talk about the prefix is not a final", talk_about_the_prefix_is_not_a_final),
    ("final with no reply before it", final_with_no_reply_before_it),
    ("closest reply is the draft", closest_reply_is_the_draft),
    ("later of two equal replies is the draft", later_of_two_equal_replies_is_the_draft),
    ("draft before the previous final is out", draft_before_the_previous_final_is_out),
    ("unchanged final", unchanged_final),
    ("meta record is not a request", meta_record_is_not_a_request),
    ("unknown record type", unknown_record_type),
    ("subagent transcript skipped", subagent_transcript_skipped),
    ("unreadable file", unreadable_file),
    ("second run adds nothing", second_run_adds_nothing),
    ("pending lists unclassified", pending_lists_unclassified),
    ("classify then labels", classify_then_labels),
    ("done writes the state", done_writes_the_state),
    ("done refuses while pending", done_refuses_while_pending),
    ("projects dir follows config", projects_dir_follows_config),
]


def main() -> None:
    failures = 0
    for name, case in CASES:
        with tempfile.TemporaryDirectory() as folder:
            try:
                ok = case(Path(folder))
            except Exception as error:  # noqa: BLE001 - a crash in one case is a failure of that case
                print(f"     {type(error).__name__}: {error}")
                ok = False
        print(f"{'ok ' if ok else 'FAIL'} {name}")
        failures += not ok
    print("ALL PASS" if not failures else f"FAILURES: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
