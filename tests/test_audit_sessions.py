#!/usr/bin/env python3
"""Check the session audit against fake transcripts in a temporary folder.

Run: uv run --no-project --python ">=3.14" tests/test_audit_sessions.py
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
from collections import Counter
from collections.abc import Callable
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "audit_sessions.py"
SPEC = importlib.util.spec_from_file_location("audit_sessions", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
audit_sessions = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit_sessions)

STAMP = "2026-11-03T10:00:00Z"
# A line that `--sessions` prints: a check name, a start date, and a session ID.
SESSION_LINE = re.compile(r"^(?:tests|debugging|delegation|prose|reviews|git-guard|accessibility|advisor) \S+ \S+$")


def tool_use(name: str, tool_input: dict[str, object]) -> str:
    """Return one transcript line for an assistant event with one tool call."""
    block = {"type": "tool_use", "name": name, "input": tool_input}
    return json.dumps({"type": "assistant", "timestamp": STAMP, "message": {"content": [block]}})


def tests_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["tests"])


def debugging_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["debugging"])


def delegation_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["delegation"])


def user_prompt(content: object, **extra: object) -> str:
    """Return one transcript line for a user event."""
    return json.dumps({"type": "user", "timestamp": STAMP, "message": {"content": content}, **extra})


def reply(text: str) -> str:
    """Return one transcript line for an assistant event with one text block."""
    return json.dumps({"type": "assistant", "timestamp": STAMP, "message": {"content": [{"type": "text", "text": text}]}})


def write_to_test_file_counts_the_pattern(_folder: Path) -> bool:
    line = tool_use("Write", {"file_path": "tests/test_x.py", "content": "from unittest.mock import MagicMock\n"})
    counts = tests_counts([line])
    return counts.get("MagicMock") == 1 and counts.get("edited") == 1 and counts.get("flagged") == 1


def edit_counts_only_added_lines(_folder: Path) -> bool:
    old = "a\nvi.mock('x')\n"
    new = "a\nvi.mock('x')\nvi.mock('y')\n"
    line = tool_use("Edit", {"file_path": "src/a.test.tsx", "old_string": old, "new_string": new})
    return tests_counts([line]).get("vi.mock") == 1


def edit_of_other_file_counts_nothing(_folder: Path) -> bool:
    line = tool_use("Edit", {"file_path": "src/app.py", "old_string": "", "new_string": "MagicMock()\n"})
    return tests_counts([line]) == {}


def malformed_lines_are_skipped(_folder: Path) -> bool:
    lines = [
        "not json",
        json.dumps({"type": "assistant", "timestamp": STAMP}),
        json.dumps({"type": "mode", "timestamp": STAMP}),
        tool_use("Write", {"file_path": "conftest.py", "content": "x = cast(int, y)\n"}),
    ]
    result = audit_sessions.audit_session(lines, audit_sessions.CHECKS)
    return result.skipped == 2 and result.counts["tests"].get("cast(") == 1


def subagent_transcript_is_read_as_its_own_session(folder: Path) -> bool:
    project = folder / "project"
    (project / "session" / "subagents").mkdir(parents=True)
    line = tool_use("Write", {"file_path": "test_a.py", "content": "noqa\n"})
    (project / "session.jsonl").write_text(line + "\n", encoding="utf-8")
    (project / "session" / "subagents" / "agent.jsonl").write_text(line + "\n", encoding="utf-8")
    ids = [session_id for session_id, _ in audit_sessions.audit_projects(folder, audit_sessions.CHECKS, [])]
    return ids == ["session", "session/agent"]


def unreadable_transcript_is_listed_and_the_rest_counted(folder: Path) -> bool:
    project = folder / "project"
    (project / "broken.jsonl").mkdir(parents=True)
    line = tool_use("Write", {"file_path": "test_a.py", "content": "noqa\n"})
    (project / "session.jsonl").write_text(line + "\n", encoding="utf-8")
    unreadable: list[str] = []
    ids = [session_id for session_id, _ in audit_sessions.audit_projects(folder, audit_sessions.CHECKS, unreadable)]
    return ids == ["session"] and unreadable == ["broken"]


def run_main(folder: Path, totals: Path, *flags: str) -> int:
    """Run the audit with *totals* as the totals file, then restore the earlier value of the variable."""
    earlier = os.environ.get("SESSION_AUDIT_TOTALS")
    os.environ["SESSION_AUDIT_TOTALS"] = str(totals)
    try:
        return audit_sessions.main(["--projects", str(folder / "projects"), *flags])
    finally:
        if earlier is None:
            del os.environ["SESSION_AUDIT_TOTALS"]
        else:
            os.environ["SESSION_AUDIT_TOTALS"] = earlier


def run_records_each_session_and_no_text(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    content = "# PRIVATE-MARKER\nfrom unittest.mock import MagicMock\n"
    line = tool_use("Write", {"file_path": "tests/test_x.py", "content": content})
    (project / "session.jsonl").write_text(line + "\n", encoding="utf-8")
    totals = folder / "audit" / "totals.jsonl"
    code = run_main(folder, totals)
    recorded = totals.read_text(encoding="utf-8").splitlines()
    record = json.loads(recorded[0])
    session = record["sessions"]["session"]
    return (
        code == 0
        and len(recorded) == 1
        and "PRIVATE-MARKER" not in recorded[0]
        and "run" in record
        and session["month"] == "2026-11"
        and session["day"] == "2026-11-03"
        and session["counts"]["tests"]["MagicMock"] == 1
    )


def months_join_every_run_and_newest_record_wins(folder: Path) -> bool:
    totals = folder / "totals.jsonl"
    old = {"month": "2026-10", "skipped": 0, "counts": {"tests": {"MagicMock": 2}}}
    first = {"month": "2026-11", "skipped": 0, "counts": {"tests": {"noqa": 1}}}
    second = {"month": "2026-11", "skipped": 0, "counts": {"tests": {"noqa": 3}}}
    lines = [
        json.dumps({"run": "2026-11-01T00:00:00+00:00", "sessions": {"gone": old, "kept": first}}),
        "not json",
        json.dumps({"run": "2026-11-20T00:00:00+00:00", "sessions": {"kept": second}}),
    ]
    totals.write_text("\n".join(lines) + "\n", encoding="utf-8")
    months = audit_sessions.monthly(audit_sessions.recorded_sessions(totals).values())
    october = months["2026-10"].checks["tests"]["MagicMock"]
    november = months["2026-11"].checks["tests"]["noqa"]
    return (october.sessions, october.count, november.sessions, november.count) == (1, 2, 1, 3)


def call_patterns_skip_longer_words(_folder: Path) -> bool:
    content = "dispatch(event)\nbroadcast(x)\nforecast(y)\nmock.patch(z)\ntyping.cast(int, w)\n"
    counts = tests_counts([tool_use("Write", {"file_path": "tests/test_x.py", "content": content})])
    return counts.get("patch(") == 1 and counts.get("cast(") == 1


def javascript_test_files_count(_folder: Path) -> bool:
    paths = ("src/a.test.js", "src/b.spec.jsx", "src/c.test.mjs")
    lines = [tool_use("Write", {"file_path": path, "content": "vi.mock('x')\n"}) for path in paths]
    return tests_counts(lines).get("edited") == 3


def cut_short_totals_line_keeps_the_next_run(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    line = tool_use("Write", {"file_path": "tests/test_x.py", "content": "noqa\n"})
    (project / "session.jsonl").write_text(line + "\n", encoding="utf-8")
    totals = folder / "audit" / "totals.jsonl"
    totals.parent.mkdir()
    totals.write_text('{"run": "2026-11', encoding="utf-8")
    code = run_main(folder, totals)
    return code == 0 and "session" in audit_sessions.recorded_sessions(totals)


def debugging_skill_run_counts(_folder: Path) -> bool:
    lines = [tool_use("Skill", {"skill": "superpowers:systematic-debugging"}), tool_use("Skill", {"skill": "writing:prose-gate"})]
    return debugging_counts(lines).get("debug_skill") == 1


def tool_call_that_names_a_guide_counts(_folder: Path) -> bool:
    lines = [
        tool_use("Read", {"file_path": "/clone/plugins/debugging/guides/debugging-core.md"}),
        tool_use("Read", {"file_path": "/clone/plugins/debugging/guides/debugging.md"}),
        tool_use("Read", {"file_path": "/home/.claude/plugins/cache/rgant/debugging/0.1.0/guides/debugging.md"}),
        tool_use("Write", {"file_path": "/clone/plugins/debugging/guides/debugging.md", "content": "x"}),
        tool_use("Read", {"file_path": "/app/docs/debugging.md"}),
        tool_use("Read", {"file_path": "guides/tests.md"}),
    ]
    return debugging_counts(lines).get("guide_read") == 3


def reply_with_hypothesis_table_counts(_folder: Path) -> bool:
    table = "Facts so far:\n\n| Hypothesis | Fact A |\n| --- | --- |\n| Cache | ✓ |\n"
    forms = ["| **Hypothesis** | A |", "| `Hypothesis` | A |", "| # | Hypothesis | A |", "| Hypotheses | A |"]
    lines = [reply(table), reply("The hypothesis is a cache. | not a table |"), *(reply(form) for form in forms)]
    return debugging_counts(lines).get("table") == 1 + len(forms)


def user_prompt_with_bug_word_counts(_folder: Path) -> bool:
    lines = [
        user_prompt("The export fails on a large file"),
        user_prompt([{"type": "text", "text": "Why is the total wrong?"}]),
        user_prompt("Add a button"),
        user_prompt("The import is broken", origin={"kind": "human"}),
        user_prompt("Check why the deploy failed", origin={"kind": "loop"}),
        user_prompt("<system-reminder>a test failed</system-reminder>Add a button"),
        user_prompt("Base directory for this skill: debug a failure", isMeta=True),
        user_prompt("The summary names a bug", isCompactSummary=True),
        user_prompt("Find why the job fails", isSidechain=True),
        user_prompt("<task-notification>Agent failed</task-notification>", origin={"kind": "task-notification"}),
        user_prompt("<local-command-stdout>error</local-command-stdout>"),
        user_prompt([{"type": "tool_result", "content": "error: failed"}]),
    ]
    return debugging_counts(lines).get("bug_words") == 3


def sessions_flag_lists_bug_words_with_no_table(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    untabled = [user_prompt("The job fails"), user_prompt("It still fails")]
    (project / "untabled.jsonl").write_text("\n".join(untabled) + "\n", encoding="utf-8")
    (project / "once.jsonl").write_text(user_prompt("Review the error handling") + "\n", encoding="utf-8")
    tabled = [*untabled, reply("| Hypothesis | Fact |\n| --- | --- |\n")]
    (project / "tabled.jsonl").write_text("\n".join(tabled) + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = [line for line in out.getvalue().splitlines() if SESSION_LINE.match(line)]
    return code == 0 and listed == ["debugging 2026-11-03 untabled"]


def agent_calls_count_as_fork_or_fresh(_folder: Path) -> bool:
    lines = [
        tool_use("Agent", {"subagent_type": "fork", "prompt": "Write the tests"}),
        tool_use("Agent", {"subagent_type": "general-purpose", "prompt": "Find the config"}),
        tool_use("Agent", {"prompt": "Find the config"}),
        tool_use("Read", {"file_path": "/clone/README.md"}),
    ]
    return delegation_counts(lines) == {"fork": 1, "fresh": 2}


def fresh_call_that_asks_for_judgment_counts(_folder: Path) -> bool:
    lines = [
        tool_use("Agent", {"subagent_type": "general-purpose", "prompt": "Plan the migration of the cache"}),
        tool_use("Agent", {"prompt": "Recommend one of the two designs"}),
        tool_use("Agent", {"subagent_type": "Plan", "prompt": "Plan the migration of the cache"}),
        tool_use("Agent", {"subagent_type": "fork", "prompt": "Plan the migration of the cache"}),
        tool_use("Agent", {"subagent_type": "general-purpose", "prompt": "Read the planet page"}),
        tool_use("Agent", {"prompt": "Implement task 3 of the plan. Design: docs/plans/cache-design.md"}),
        tool_use("Agent", {"subagent_type": "web-fetch", "prompt": "Report each recommendation of the article"}),
        tool_use("Agent", {"subagent_type": "Explore", "prompt": "Find the design docs"}),
        tool_use("Agent", {"subagent_type": "claude-code-guide", "prompt": "Recommend the setting for hooks"}),
        tool_use("Agent", {"subagent_type": "advisor:advisor", "prompt": "Decide whether the plan is sound"}),
    ]
    counts = delegation_counts(lines)
    return counts.get("fresh_judgment") == 2 and counts.get("plan_agent") == 1


def advisor_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["advisor"])


def in_subagent(line: str) -> str:
    return json.dumps({**json.loads(line), "isSidechain": True})


def advisor_reply(text: str, token: str = "") -> list[str]:
    """Return the transcript of an advisor: the context of the hook, and the reply in a handback call."""
    context = ["The file x holds a guide.", f"Advisor context: the messages.\nContext token: {token}\n\nUser: hi"]
    attachment = {"type": "hook_additional_context", "hookEvent": "SubagentStart", "content": context}
    hook = json.dumps({"type": "attachment", "timestamp": STAMP, "isSidechain": True, "attachment": attachment})
    return [*([hook] if token else []), in_subagent(tool_use("SubagentHandback", {"message": text}))]


def plan_signs_and_consultations_count(_folder: Path) -> bool:
    built_in = {"type": "server_tool_use", "id": "srvtoolu_1", "name": "advisor", "input": {}}
    plan_write = tool_use("Write", {"file_path": "/repo/docs/plans/2026-cache.md", "content": "x"})
    lines = [
        tool_use("Skill", {"skill": "superpowers:writing-plans"}),
        tool_use("ExitPlanMode", {"plan": "x"}),
        plan_write,
        tool_use("Write", {"file_path": "tmp/retry-plan.md", "content": "x"}),
        in_subagent(plan_write),
        tool_use("Write", {"file_path": "docs/floorplan.md", "content": "x"}),
        tool_use("Write", {"file_path": "docs/plans/build.py", "content": "x"}),
        tool_use("Read", {"file_path": "docs/plans/cache.md"}),
        tool_use("Skill", {"skill": "superpowers:executing-plans"}),
        tool_use("Agent", {"subagent_type": "advisor:advisor", "prompt": "Review the plan"}),
        *[json.dumps({"type": "assistant", "timestamp": STAMP, "message": {"content": [built_in]}})] * 2,
    ]
    return advisor_counts(lines) == {"plan": 4, "consult": 1, "built_in": 1}


def advisor_replies_count_by_context_and_verdict(_folder: Path) -> bool:
    good = "Context: session 48bdfac6\n\n**Verdict:** `proceed with changes`. Add an expiry."
    twice = [*advisor_reply(good, "48bdfac6"), in_subagent(reply(good))]
    quoted_in_main = [reply(good)]
    return (
        advisor_counts(twice) == {"context session": 1, "verdict proceed with changes": 1}
        and advisor_counts(advisor_reply(good, "00000000")) == {"context wrong token": 1, "verdict proceed with changes": 1}
        and advisor_counts(advisor_reply("`Context: brief only`\n\n1. **Verdict:** Proceed. Sound."))
        == {"context brief only": 1, "verdict proceed": 1}
        and advisor_counts(advisor_reply("Context: brief only\n\nI cannot say.")) == {"context brief only": 1, "verdict none": 1}
        and advisor_counts(quoted_in_main) == {}
    )


def advisor_note_is_not_a_reply_and_each_follow_up_is(_folder: Path) -> bool:
    def said(text: str, stop_reason: str) -> str:
        message = {"role": "assistant", "stop_reason": stop_reason, "content": [{"type": "text", "text": text}]}
        return json.dumps({"type": "assistant", "timestamp": STAMP, "isSidechain": True, "message": message})

    lines = [
        said("Context: brief only. I will check the code.", "tool_use"),
        said("Context: brief only\n\n**Verdict:** `proceed`. Sound.", "end_turn"),
        said("Context: brief only\n\n**Verdict:** `proceed`. The new step is sound too.", "end_turn"),
    ]
    return advisor_counts(lines) == {"context brief only": 2, "verdict proceed": 2}


def sessions_flag_lists_a_plan_with_no_advice(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    plan = tool_use("Skill", {"skill": "superpowers:writing-plans"})
    consult = tool_use("Agent", {"subagent_type": "advisor:advisor", "prompt": "Review it"})
    block = {"type": "server_tool_use", "id": "srvtoolu_1", "name": "advisor", "input": {}}
    built_in = json.dumps({"type": "assistant", "timestamp": STAMP, "message": {"content": [block]}})
    for name, lines in {"missed": [plan], "consulted": [plan, consult], "before": [plan, built_in], "no-plan": [consult]}.items():
        (project / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = [line for line in out.getvalue().splitlines() if SESSION_LINE.match(line) and line.startswith("advisor ")]
    return code == 0 and listed == ["advisor 2026-11-03 missed"]


def sessions_flag_lists_fresh_judgment_and_plan_agent_calls(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    planned = tool_use("Agent", {"prompt": "Design the retry"})
    (project / "planned.jsonl").write_text(planned + "\n", encoding="utf-8")
    plan_agent = tool_use("Agent", {"subagent_type": "Plan", "prompt": "Write plan A for the retry"})
    (project / "plan-agent.jsonl").write_text(plan_agent + "\n", encoding="utf-8")
    forked = tool_use("Agent", {"subagent_type": "fork", "prompt": "Design the retry"})
    (project / "forked.jsonl").write_text(forked + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = sorted(line for line in out.getvalue().splitlines() if SESSION_LINE.match(line))
    return code == 0 and listed == ["delegation 2026-11-03 plan-agent", "delegation 2026-11-03 planned"]


def write_fork(folder: Path, spawn_id: str, meta_text: str | None = None) -> None:
    """Write a fork transcript that copies its parent's history up to the call that started it.

    *meta_text* replaces the `meta.json` that Claude Code writes, for a subagent that is not a fork
    or a meta file that is broken.
    """
    agents = folder / "projects" / "project" / "session" / "subagents"
    agents.mkdir(parents=True)
    spawn = {"type": "tool_use", "id": "toolu_spawn", "name": "Agent", "input": {"subagent_type": "fork", "prompt": "Write it"}}
    lines = [
        tool_use("Agent", {"prompt": "Find the config"}),
        json.dumps({"type": "assistant", "timestamp": STAMP, "message": {"content": [spawn]}}),
        tool_use("Agent", {"prompt": "Read the page"}),
    ]
    (agents / "agent-fork.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    meta = {"agentType": "fork", "isFork": True, "toolUseId": spawn_id, "parentAgentId": "parent", "spawnDepth": 2}
    text = json.dumps(meta) if meta_text is None else meta_text
    (agents / "agent-fork.meta.json").write_text(text, encoding="utf-8")


def fork_delegation_counts(folder: Path, uncut: list[str] | None = None) -> dict[str, int]:
    results = dict(audit_sessions.audit_projects(folder / "projects", audit_sessions.CHECKS, [], uncut))
    return dict(results["session/agent-fork"].counts["delegation"])


def fork_skips_the_history_it_inherits(folder: Path) -> bool:
    write_fork(folder, "toolu_spawn")
    return fork_delegation_counts(folder) == {"fresh": 1}


def fork_with_no_spawn_call_counts_every_event_and_is_listed(folder: Path) -> bool:
    write_fork(folder, "toolu_missing")
    uncut: list[str] = []
    return fork_delegation_counts(folder, uncut) == {"fork": 1, "fresh": 2} and uncut == ["session/agent-fork"]


def subagent_that_is_not_a_fork_keeps_every_event(folder: Path) -> bool:
    write_fork(folder, "toolu_spawn", json.dumps({"agentType": "general-purpose", "isFork": False, "toolUseId": "toolu_spawn"}))
    return fork_delegation_counts(folder) == {"fork": 1, "fresh": 2}


def broken_meta_file_keeps_every_event(folder: Path) -> bool:
    write_fork(folder, "toolu_spawn", '{"isFork": true, "toolUseId": ')
    return fork_delegation_counts(folder) == {"fork": 1, "fresh": 2}


def report_of_keyless_check_has_only_month_sessions_skipped(_folder: Path) -> bool:
    months = {"2026-11": audit_sessions.MonthTotals(sessions=1)}
    lines = audit_sessions.report(months, ["delegation"]).splitlines()
    rows = [line for line in lines if line.startswith("|")]
    return rows == ["| Period | Sessions | Skipped |", "| --- | --- | --- |", "| 2026-11 | 1 | 0 |"]


def empty_projects_records_nothing(folder: Path) -> bool:
    (folder / "projects").mkdir()
    totals = folder / "audit" / "totals.jsonl"
    return run_main(folder, totals) == 1 and not totals.exists()


def multi_edit_counts_added_lines_of_each_edit(_folder: Path) -> bool:
    edits = [
        {"old_string": "a\n", "new_string": "a\nvi.mock('x')\n"},
        "not an edit",
        {"old_string": "", "new_string": "noqa\n"},
    ]
    line = tool_use("MultiEdit", {"file_path": "src/a.test.tsx", "edits": edits})
    counts = tests_counts([line])
    return counts.get("vi.mock") == 1 and counts.get("noqa") == 1 and counts.get("edited") == 1 and counts.get("flagged") == 2


def sessions_flag_lists_test_edits_with_a_pattern(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    risky = tool_use("Write", {"file_path": "tests/test_x.py", "content": "x = cast(int, y)\n"})
    (project / "risky.jsonl").write_text(risky + "\n", encoding="utf-8")
    plain = tool_use("Write", {"file_path": "tests/test_x.py", "content": "x = 1\n"})
    (project / "plain.jsonl").write_text(plain + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = [line for line in out.getvalue().splitlines() if SESSION_LINE.match(line)]
    return code == 0 and listed == ["tests 2026-11-03 risky"]


def main_says_which_fork_has_no_spawn_call(folder: Path) -> bool:
    write_fork(folder, "toolu_missing")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl")
    message = "Fork session/agent-fork has no spawn call, so its copied history counts twice."
    return code == 0 and message in out.getvalue().splitlines()


def main_says_which_transcript_it_could_not_read(folder: Path) -> bool:
    project = folder / "projects" / "project"
    (project / "broken.jsonl").mkdir(parents=True)
    line = tool_use("Write", {"file_path": "test_a.py", "content": "noqa\n"})
    (project / "session.jsonl").write_text(line + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl")
    message = "Could not read the transcript of session broken."
    return code == 0 and message in out.getvalue().splitlines()


def monthly_counts_only_sessions_above_zero(_folder: Path) -> bool:
    zero = audit_sessions.SessionResult(started="2026-11-01", skipped=0, counts={"tests": Counter({"noqa": 0})})
    some = audit_sessions.SessionResult(started="2026-11-02", skipped=0, counts={"tests": Counter({"noqa": 2})})
    total = audit_sessions.monthly([zero, some])["2026-11"].checks["tests"]["noqa"]
    return (total.sessions, total.count) == (1, 2)


def session_month_comes_from_the_first_timestamp(_folder: Path) -> bool:
    lines = [
        json.dumps({"type": "mode", "timestamp": "2026-10-31T23:00:00Z"}),
        json.dumps({"type": "mode", "timestamp": "2026-11-01T01:00:00Z"}),
    ]
    return audit_sessions.audit_session(lines, audit_sessions.CHECKS).month == "2026-10"


def json_line_that_is_not_an_object_is_skipped(_folder: Path) -> bool:
    lines = ["[]", "3", '"text"', "null", tool_use("Write", {"file_path": "conftest.py", "content": "noqa\n"})]
    result = audit_sessions.audit_session(lines, audit_sessions.CHECKS)
    return result.skipped == 4 and result.counts["tests"].get("noqa") == 1


def debugging_skill_name_must_end_with_the_skill(_folder: Path) -> bool:
    lines = [tool_use("Skill", {"skill": "superpowers:systematic-debugging-notes"}), tool_use("Skill", {"skill": "systematic-debugging"})]
    return debugging_counts(lines).get("debug_skill") == 1


def prose_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["prose"])


def reviews_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["reviews"])


def doc_edit_and_gate_runs_count(_folder: Path) -> bool:
    lines = [
        tool_use("Edit", {"file_path": "/repo/docs/setup.md", "old_string": "a", "new_string": "b"}),
        tool_use("Write", {"file_path": "/repo/CLAUDE.md", "content": "x"}),
        tool_use("Write", {"file_path": "/Users/x/.claude/projects/p/memory/note.md", "content": "x"}),
        tool_use("Write", {"file_path": "/private/tmp/draft.md", "content": "x"}),
        tool_use("Write", {"file_path": "/repo/app.py", "content": "x"}),
        tool_use("Bash", {"command": 'uv run "/p/skills/prose-gate/check_prose.py"'}),
        tool_use("Bash", {"command": "uv run plugins/writing/tests/test_check_prose.py"}),
        tool_use("Bash", {"command": "grep -n x plugins/writing/skills/prose-gate/check_prose.py"}),
        tool_use("Bash", {"command": "cd /repo && plugins/writing/skills/prose-gate/check_prose.py --files a.md"}),
        tool_use("Skill", {"skill": "writing:prose-gate"}),
    ]
    return prose_counts(lines) == {"doc_edit": 1, "gate": 3}


def review_findings_count(_folder: Path) -> bool:
    finding = {"file": "README.md", "summary": "s", "failure_scenario": "f"}
    code = {"file": "app.py", "summary": "s", "failure_scenario": "f"}
    lines = [
        reply("Two findings.\n\n```json\n" + json.dumps([finding, code]) + "\n```"),
        reply("No findings.\n\n```json\n[]\n```"),
        reply('Some data.\n\n```json\n[{"name": "x"}]\n```'),
        tool_use("ReportFindings", {"findings": [code]}),
    ]
    return reviews_counts(lines) == {"review": 3, "findings": 3, "doc_findings": 1}


def sessions_flag_lists_doc_edits_and_reviews(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    doc = tool_use("Write", {"file_path": "/repo/README.md", "content": "x"})
    code = {"file": "app.py", "summary": "s", "failure_scenario": "f"}
    review = reply("```json\n" + json.dumps([code]) + "\n```")
    (project / "docs.jsonl").write_text(doc + "\n", encoding="utf-8")
    (project / "review.jsonl").write_text(review + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = sorted(line for line in out.getvalue().splitlines() if SESSION_LINE.match(line))
    return listed == ["prose 2026-11-03 docs", "reviews 2026-11-03 review"]


def split_reports_before_and_from_a_date(folder: Path) -> bool:
    totals = folder / "totals.jsonl"
    entry = {"skipped": 0, "counts": {"tests": {"noqa": 1}}}
    sessions = {
        "early": {"month": "2026-11", "day": "2026-11-20", **entry},
        "late": {"month": "2026-11", "day": "2026-11-27", **entry},
        "october": {"month": "2026-10", **entry},
        "undated": {"month": "2026-11", **entry},
        "unknown": {"month": "unknown", **entry},
    }
    totals.write_text(json.dumps({"run": "2026-12-01T00:00:00+00:00", "sessions": sessions}) + "\n", encoding="utf-8")
    rows = audit_sessions.monthly(audit_sessions.recorded_sessions(totals).values(), "2026-11-25")
    sizes = {name: totals.sessions for name, totals in rows.items()}
    return sizes == {"before 2026-11-25": 2, "from 2026-11-25": 1, "2026-11, no date": 1, "unknown": 1}


def split_flag_prints_the_rows(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    (project / "session.jsonl").write_text(tool_use("Bash", {"command": "ls"}) + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl", "--split", "2026-11-04")
    return code == 0 and "| before 2026-11-04 |" in out.getvalue() and "| 2026-11 |" not in out.getvalue()


G = "git"  # A literal git verb in a shell command that writes this file would trip the git-guard hook.


def bash_call(call_id: str, command: str, message_id: str = "") -> str:
    """Return one transcript line for a Bash call. Each call has its own message unless *message_id* names one."""
    block = {"type": "tool_use", "id": call_id, "name": "Bash", "input": {"command": command}}
    message = {"id": message_id or f"msg_{call_id}", "content": [block]}
    return json.dumps({"type": "assistant", "timestamp": STAMP, "message": message})


def bash_result(call_id: str, text: str = "", is_error: bool = False) -> str:
    return user_prompt([{"type": "tool_result", "tool_use_id": call_id, "content": text, "is_error": is_error}])


def guard_block(call_id: str) -> str:
    text = "PreToolUse:Bash hook error: [the hook command]: BLOCKED: that git subcommand mutates git state"
    return bash_result(call_id, text, is_error=True)


def git_guard_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["git-guard"])


def guard_blocks_count_by_verb(_folder: Path) -> bool:
    lines = [
        bash_call("a", f"cd /repo && {G} -C /repo commit -m 'add a file'"),
        guard_block("a"),
        user_prompt("Go on"),
        bash_call("b", f"{G} log -- add"),
        guard_block("b"),
        user_prompt("Go on"),
        bash_call("c", "tool --writebaseline"),
        bash_result("c", "PreToolUse:Bash hook error: [the hook command]: BLOCKED: --writebaseline mass-suppresses", is_error=True),
    ]
    return git_guard_counts(lines) == {"blocked": 2, "blocked commit": 1, "blocked other": 1}


def guard_block_names_the_verb_that_the_hook_denies(_folder: Path) -> bool:
    lines = [
        bash_call("a", f"{G} apply fix.patch && {G} push"),
        guard_block("a"),
        user_prompt("Go on"),
        bash_call("b", f"{G} worktree add -Bfeature-x ../w HEAD~3"),
        guard_block("b"),
        user_prompt("Go on"),
        # A folder that is a linked worktree at the time of the block can be gone at the time of the audit.
        bash_call("c", f"{G} -C /tmp/gone-worktree commit -m x"),
        guard_block("c"),
    ]
    return git_guard_counts(lines) == {"blocked": 3, "blocked push": 1, "blocked worktree": 1, "blocked commit": 1}


def denied_command_before_the_user_replies_is_a_repeat(_folder: Path) -> bool:
    lines = [
        bash_call("a", f"{G} checkout a.py", "msg_1"),
        guard_block("a"),
        bash_call("same message", f"{G} restore a.py", "msg_1"),
        guard_block("same message"),
        bash_call("read-only", f"{G} status"),
        bash_result("read-only"),
        bash_call("repeat", f"{G} restore a.py"),
        guard_block("repeat"),
        user_prompt("Use the backup"),
        bash_call("after the reply", f"{G} stash"),
        guard_block("after the reply"),
    ]
    counts = git_guard_counts(lines)
    return counts.get("repeat") == 1 and counts.get("blocked") == 4 and "ran" not in counts


def denied_command_that_ran_counts(_folder: Path) -> bool:
    lines = [
        bash_call("ok", f"{G} stash"),
        bash_result("ok", "Saved working directory"),
        bash_call("failed", f"{G} checkout missing"),
        bash_result("failed", "Exit code 1\nerror: pathspec", is_error=True),
        bash_call("refused", f"{G} push"),
        bash_result("refused", "Permission for this action was denied", is_error=True),
        bash_call("other hook", f"{G} push"),
        bash_result("other hook", "PreToolUse:Bash hook error: [other]: no", is_error=True),
        bash_call("read-only", f"{G} diff"),
        bash_result("read-only"),
        bash_call("no result", f"{G} push"),
    ]
    return git_guard_counts(lines) == {"ran": 2, "ran stash": 1, "ran checkout": 1}


def guard_state_does_not_pass_to_the_next_session(_folder: Path) -> bool:
    git_guard_counts([bash_call("a", f"{G} stash"), guard_block("a")])
    return git_guard_counts([bash_call("b", f"{G} stash"), guard_block("b")]) == {"blocked": 1, "blocked stash": 1}


def sessions_flag_lists_guard_repeats_and_misses(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    blocked = [bash_call("a", f"{G} stash"), guard_block("a")]
    sessions = {
        "blocked-once": blocked,
        "repeated": [*blocked, bash_call("b", f"{G} stash"), guard_block("b")],
        "ran": [bash_call("a", f"{G} stash"), bash_result("a")],
    }
    for name, lines in sessions.items():
        (project / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = sorted(line for line in out.getvalue().splitlines() if SESSION_LINE.match(line))
    return listed == ["git-guard 2026-11-03 ran", "git-guard 2026-11-03 repeated"]


def sessions_flag_lists_the_newest_session_first(folder: Path) -> bool:
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    line = tool_use("Write", {"file_path": "/repo/README.md", "content": "x"})
    undated = json.loads(line)
    del undated["timestamp"]
    (project / "a-old.jsonl").write_text(line.replace(STAMP, "2026-11-01T10:00:00Z") + "\n", encoding="utf-8")
    (project / "b-new.jsonl").write_text(line.replace(STAMP, "2026-11-20T10:00:00Z") + "\n", encoding="utf-8")
    (project / "c-undated.jsonl").write_text(json.dumps(undated) + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = [line for line in out.getvalue().splitlines() if SESSION_LINE.match(line)]
    return listed == ["prose 2026-11-20 b-new", "prose 2026-11-01 a-old", "prose unknown c-undated"]


def guide_load(*texts: str, kind: str = "hook_additional_context") -> str:
    """Return the attachment line that Claude Code writes when hooks add context, with one text for each hook."""
    return json.dumps({"type": "attachment", "timestamp": STAMP, "attachment": {"type": kind, "content": list(texts)}})


GUIDE_CONTEXT = (
    "The accessibility plugin adds this guide, because you work on a UI file. The file /x/accessibility-core.md holds the guide."
)


def accessibility_counts(lines: list[str]) -> dict[str, int]:
    return dict(audit_sessions.audit_session(lines, audit_sessions.CHECKS).counts["accessibility"])


def ui_edits_and_guide_loads_count(_folder: Path) -> bool:
    lines = [
        tool_use("Write", {"file_path": "/r/src/Card.tsx", "content": "export {}"}),
        tool_use("Edit", {"file_path": "/r/src/card.css", "old_string": "a", "new_string": "b"}),
        tool_use("Edit", {"file_path": "/r/src/card.ts", "old_string": "a", "new_string": "return html`<p></p>`"}),
        tool_use("Edit", {"file_path": "/r/src/nav.js", "old_string": "a", "new_string": "document.title = title;"}),
        guide_load("Another hook adds this text.", GUIDE_CONTEXT),
        json.dumps({**json.loads(tool_use("Edit", {"file_path": "/a/build/app/Card.tsx", "new_string": "b"})), "cwd": "/a/build/app"}),
        guide_load(GUIDE_CONTEXT),
    ]
    others = [
        tool_use("Edit", {"file_path": "/r/src/card.ts", "old_string": "return html`<p></p>`", "new_string": "return 1"}),
        tool_use("Edit", {"file_path": "/r/node_modules/a/nav.js", "old_string": "a", "new_string": "document.title = title;"}),
        tool_use("Write", {"file_path": "/r/main.py", "content": "document.title"}),
        tool_use("Read", {"file_path": "/r/src/Card.tsx"}),
        tool_use("Bash", {"command": "cat src/Card.tsx"}),
        guide_load("Another hook adds this text."),
        guide_load(f"Another hook quotes the guide. {GUIDE_CONTEXT}"),
        guide_load(GUIDE_CONTEXT, kind="hook_success"),
    ]
    expected = {"ui_edit": 5, "guide_load": 2, "guided_session": 1, "edit_before_guide": 4, "page_title": 1}
    return accessibility_counts(lines) == expected and accessibility_counts(others) == {}


def page_change_parts_count(_folder: Path) -> bool:
    router = "history.pushState(null, '', url);\nmain.focus();\ndocument.title = page.title;\n"
    lines = [
        tool_use("Write", {"file_path": "/r/src/router.ts", "content": router}),
        tool_use("Edit", {"file_path": "/r/src/App.tsx", "old_string": "a", "new_string": "window.addEventListener('popstate', show)"}),
        tool_use("Edit", {"file_path": "/r/src/Page.tsx", "old_string": "a", "new_string": "<title>{title}</title>"}),
        tool_use("Edit", {"file_path": "/r/src/Tab.tsx", "old_string": "a", "new_string": "if (document.title === title) return;"}),
        tool_use(
            "Edit",
            {
                "file_path": "/r/src/hash.ts",
                "old_string": "a",
                "new_string": "window.onhashchange = show; addEventListener('hashchange', show)",
            },
        ),
        tool_use("Edit", {"file_path": "/r/src/focus.ts", "old_string": "a", "new_string": "main.tabIndex = -1;\nmain.focus();"}),
        tool_use(
            "Edit",
            {"file_path": "/r/src/Tabs.tsx", "old_string": "a", "new_string": "history.replaceState(null, '', url); autofocus(tab);"},
        ),
        tool_use(
            "Edit", {"file_path": "/r/src/Icon.tsx", "old_string": "a", "new_string": "<svg viewBox='0 0 9 9'>\n<title>Find</title></svg>"}
        ),
        tool_use("Write", {"file_path": "/r/notes.md", "content": router}),
    ]
    expected = {"ui_edit": 8, "page_change": 3, "focus_move": 2, "page_title": 2}
    return accessibility_counts(lines) == expected


def sessions_flag_lists_page_changes_that_break_the_rule(folder: Path) -> bool:
    change = "history.pushState(null, '', url);"
    texts = {
        "complete": change + " main.focus(); document.title = t;",
        "no-focus": change + " document.title = t;",
        "no-title": change + " main.focus();",
    }
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    for name, text in texts.items():
        edit = tool_use("Write", {"file_path": "/r/src/router.ts", "content": text})
        (project / f"{name}.jsonl").write_text(guide_load(GUIDE_CONTEXT) + "\n" + edit + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = {line.split()[-1] for line in out.getvalue().splitlines() if SESSION_LINE.match(line)}
    return code == 0 and listed == {"no-focus", "no-title"}


def sessions_flag_lists_ui_edits_with_no_guide(folder: Path) -> bool:
    edit = tool_use("Write", {"file_path": "/r/src/Card.tsx", "content": "export {}"})
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    (project / "unguided.jsonl").write_text(edit + "\n", encoding="utf-8")
    (project / "guided.jsonl").write_text(guide_load(GUIDE_CONTEXT) + "\n" + edit + "\n", encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = run_main(folder, folder / "totals.jsonl", "--sessions")
    listed = [line for line in out.getvalue().splitlines() if SESSION_LINE.match(line)]
    return code == 0 and listed == ["accessibility 2026-11-03 unguided"]


def model_reply(model: str) -> str:
    return json.dumps({"type": "assistant", "timestamp": STAMP, "message": {"model": model, "content": []}})


def session_model_is_the_first_real_one(_folder: Path) -> bool:
    lines = [user_prompt("hi"), model_reply("<synthetic>"), model_reply("claude-opus-5-6"), model_reply("claude-haiku-5-5")]
    return (
        audit_sessions.audit_session(lines, audit_sessions.CHECKS).model == "claude-opus-5-6"
        and audit_sessions.audit_session([user_prompt("hi")], audit_sessions.CHECKS).model == "unknown"
    )


def by_model_splits_each_row(folder: Path) -> bool:
    """An older record has no model, and `--by-model` works with and without `--split`."""
    totals = folder / "totals.jsonl"
    old = {"month": "2026-10", "day": "2026-10-05", "skipped": 0, "counts": {}}
    totals.write_text(json.dumps({"run": "2026-10-06", "sessions": {"old": old}}) + "\n", encoding="utf-8")
    project = folder / "projects" / "project"
    project.mkdir(parents=True)
    for name, model in (("a", "claude-opus-5-6"), ("b", "claude-sonnet-5-6"), ("c", "claude-sonnet-5-6")):
        (project / f"{name}.jsonl").write_text(model_reply(model) + "\n", encoding="utf-8")
    rows: list[list[str]] = []
    for flags in (["--by-model"], ["--by-model", "--split", "2026-11-01"]):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            run_main(folder, totals, *flags)
        table = out.getvalue().split("## tests")[1].split("##")[0]
        rows.append(
            [
                " ".join(line.split("|")[1:3]).strip()
                for line in table.splitlines()
                if line.startswith("| 20") or line.startswith(("| before", "| from"))
            ]
        )
    months = ["2026-10 unknown   1", "2026-11 claude-opus-5-6   1", "2026-11 claude-sonnet-5-6   2"]
    sides = ["before 2026-11-01 unknown   1", "from 2026-11-01 claude-opus-5-6   1", "from 2026-11-01 claude-sonnet-5-6   2"]
    return rows == [months, sides]


CASES: list[tuple[str, Callable[[Path], bool]]] = [
    ("a git-guard block names the verb that the hook denies", guard_block_names_the_verb_that_the_hook_denies),
    ("a Write to a test file counts the pattern", write_to_test_file_counts_the_pattern),
    ("an Edit counts only the added lines", edit_counts_only_added_lines),
    ("an Edit of a file that is not a test counts nothing", edit_of_other_file_counts_nothing),
    ("a malformed line and a user or assistant event with no message are skipped", malformed_lines_are_skipped),
    ("a subagent transcript is read as its own session", subagent_transcript_is_read_as_its_own_session),
    ("an unreadable transcript is listed, and the rest are counted", unreadable_transcript_is_listed_and_the_rest_counted),
    ("a run records each session and no transcript text", run_records_each_session_and_no_text),
    ("months join every run, and the newest record of a session wins", months_join_every_run_and_newest_record_wins),
    ("a folder with no transcripts records nothing", empty_projects_records_nothing),
    ("a call pattern does not match a longer word", call_patterns_skip_longer_words),
    ("a JavaScript test file counts as a test file", javascript_test_files_count),
    ("a cut-short totals line does not swallow the next run", cut_short_totals_line_keeps_the_next_run),
    ("a run of systematic-debugging counts", debugging_skill_run_counts),
    ("a Read of a debugging guide counts, and a write or another file does not", tool_call_that_names_a_guide_counts),
    ("a reply with a Hypothesis table counts, in each common form", reply_with_hypothesis_table_counts),
    ("a user prompt with a bug word counts, and a subagent brief or other user event does not", user_prompt_with_bug_word_counts),
    ("--sessions lists a session with bug words in two prompts and no table", sessions_flag_lists_bug_words_with_no_table),
    ("an Agent call counts as a fork or a fresh subagent, and another tool does not", agent_calls_count_as_fork_or_fresh),
    (
        "a fresh judgment call counts, a Plan call counts apart, a fork, reader or advisor does not",
        fresh_call_that_asks_for_judgment_counts,
    ),
    ("--sessions lists a session with a fresh judgment call or a Plan agent call", sessions_flag_lists_fresh_judgment_and_plan_agent_calls),
    ("a fork transcript skips the history it copies from its parent", fork_skips_the_history_it_inherits),
    ("a fork transcript with no spawn call counts every event and is listed", fork_with_no_spawn_call_counts_every_event_and_is_listed),
    ("a subagent that is not a fork keeps every event", subagent_that_is_not_a_fork_keeps_every_event),
    ("a broken meta file keeps every event", broken_meta_file_keeps_every_event),
    ("a MultiEdit counts the added lines of each edit", multi_edit_counts_added_lines_of_each_edit),
    ("--sessions lists a session with a test-file pattern", sessions_flag_lists_test_edits_with_a_pattern),
    ("main names a fork that has no spawn call", main_says_which_fork_has_no_spawn_call),
    ("main names a transcript that it could not read", main_says_which_transcript_it_could_not_read),
    ("a month counts only the sessions with a count above 0", monthly_counts_only_sessions_above_zero),
    ("a session month comes from its first timestamp", session_month_comes_from_the_first_timestamp),
    ("a JSON line that is not an object is skipped", json_line_that_is_not_an_object_is_skipped),
    ("a skill name that only contains systematic-debugging does not count", debugging_skill_name_must_end_with_the_skill),
    ("the report of a check with no keys has only Month, Sessions and Skipped", report_of_keyless_check_has_only_month_sessions_skipped),
    ("a doc edit and a gate run count, and an agent file, memory, draft, or gate test does not", doc_edit_and_gate_runs_count),
    ("a review array counts its findings and doc findings, and other JSON does not", review_findings_count),
    ("--sessions lists a doc edit with no gate and a review with no doc finding", sessions_flag_lists_doc_edits_and_reviews),
    ("--split puts each dated session on its side, and an undated one in its own row", split_reports_before_and_from_a_date),
    ("--split prints the before and from rows, not months", split_flag_prints_the_rows),
    ("a git-guard block counts by its verb, and a --writebaseline block does not", guard_blocks_count_by_verb),
    ("a denied command after a block and before a user reply is a repeat", denied_command_before_the_user_replies_is_a_repeat),
    ("a denied command that ran counts, and a refused one does not", denied_command_that_ran_counts),
    ("a block in one session does not make a repeat in the next", guard_state_does_not_pass_to_the_next_session),
    ("--sessions lists a git-guard repeat and a denied command that ran", sessions_flag_lists_guard_repeats_and_misses),
    ("a UI edit and a guide load count, and other files and hooks do not", ui_edits_and_guide_loads_count),
    ("a page change, its focus and its title count", page_change_parts_count),
    ("--sessions lists a page change with no focus or no title", sessions_flag_lists_page_changes_that_break_the_rule),
    ("--sessions lists a session with a UI edit and no guide", sessions_flag_lists_ui_edits_with_no_guide),
    (
        "a plan sign, a consultation and a built-in advisor call count, and a plan in a subagent does not",
        plan_signs_and_consultations_count,
    ),
    ("an advisor reply counts once, by its context and its verdict", advisor_replies_count_by_context_and_verdict),
    ("a note before a tool call is not an advisor reply, and each follow-up reply is", advisor_note_is_not_a_reply_and_each_follow_up_is),
    ("--sessions lists a plan with no advice", sessions_flag_lists_a_plan_with_no_advice),
    ("the model of a session is its first real one, or unknown", session_model_is_the_first_real_one),
    ("--by-model gives each model its own row, and an older record is unknown", by_model_splits_each_row),
    ("--sessions lists the newest session first, and one with no date last", sessions_flag_lists_the_newest_session_first),
]


def main() -> None:
    failures = 0
    for name, case in CASES:
        with tempfile.TemporaryDirectory() as folder:
            try:
                ok = case(Path(folder))
            except Exception as error:  # A crash in one case fails that case, and the other cases still run.
                print(f"     {type(error).__name__}: {error}")
                ok = False
        print(f"{'ok ' if ok else 'FAIL'} {name}")
        failures += not ok
    print("ALL PASS" if not failures else f"FAILURES: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
