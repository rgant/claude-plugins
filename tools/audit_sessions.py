#!/usr/bin/env python3
"""Count, for each month, how Claude's sessions follow the guides of the plugins in this repo.

Rob runs this by hand, and a SessionStart hook runs `audit_reminder.py` to remind him when a run is
due. The audit reads each transcript under `~/.claude/projects`, one line at a time. A subagent
transcript counts as its own session, because a subagent loads the same guides, and its edits do not
appear in the parent transcript. A subagent gets the writing guides from the shared CLAUDE.md. It gets
the coding rules, the debugging and delegation cores, and the review checks from the `SubagentStart`
hooks of the `coding`, `debugging`, `delegation` and `reviews` plugins.

Each entry in `CHECKS` counts things in one transcript event, and its `flagged` function names the
sessions that `--sessions` lists. The `tests` check counts the added lines of a test-file edit that
hold a pattern which `plugins/coding/guides/tests.md` warns about. A mock of a third-party SDK is
correct, so a count is a reason to read the session, not a fault. The `debugging` check counts a run
of `systematic-debugging`, a Read of a debugging guide, a reply with the hypothesis
table that `plugins/debugging/guides/debugging-core.md` asks for, and a user prompt with a bug word.
A session with bug words in two or more user prompts and no table is a reason to read it. A bug word
in one prompt is often incidental, as in a review request, while a session with a real miss returns
to the bug. The `delegation` check counts each
Agent call as a fork or a fresh subagent. It also counts each fresh call whose brief asks for a plan,
a design or a choice, because `plugins/delegation/guides/delegation-core.md` gives that work to a
fork. `JUDGMENT_ASK` says which briefs count. A session with such a call is a reason to read it.
The `prose` check counts each edit of a Markdown document and each run of the prose gate that
`plugins/writing/skills/prose-gate/SKILL.md` asks for, so a session that edits a document and never
runs the gate is a reason to read it. The `reviews` check counts the findings of each code review,
and the findings on a Markdown file, because the living-docs checks of
`plugins/reviews/guides/review-checks.md` report a doc that a diff makes false.

The `git-guard` check counts each git command that the `git-guard` hook blocks, by verb. `blocked
other` counts a command in which only an argument looks like a denied verb, or a read-only command
that the hook now permits. `repeat` counts a denied command that Claude sends after a block and before the user
replies, because Claude must stop there and tell the user. `ran` counts a command that the hook now
denies but that ran, so the guard was off, or its rule is newer than the session. The check cannot
see work that Claude loses outside git, or a git form that the hook does not know. It also cannot see
that Claude, after a block, reached the same undo another way, as with `git show HEAD:<file>` into
the file.

The `accessibility` check counts each `Write` and `Edit` of a UI file as `ui_edit`, and each time
that the hook of the `accessibility` plugin added its guide as `guide_load`. A session with a UI
edit and no guide load is a reason to read it, because the hook can be broken. A session from before
the plugin was installed has no guide load either, so its flag is a false alarm. `edit_before_guide`
counts the UI edits that came before the first guide load, because the guide cannot help them. A
session with no guide load adds nothing to it. `guided_session` counts a session or a subagent with a
guide load once, but a compact can add a second `guide_load`. The hook runs after the call, so a session that starts
with an edit always adds one. `page_change` counts a UI edit that adds a page change without a
reload, `focus_move` one that moves focus, and `page_title` one that sets the title. A session with a
page change that never moves focus or never sets the title is a reason to read it, because the guide
asks for both. The check knows a page change by a call of the browser, so it misses the navigation of
a framework router. The check tests a script by the lines that the edit adds, because the file can
change after the session. So it misses an edit whose added lines hold no such code. It also misses
each edit through Bash, and it counts an edit that failed.

The `advisor` check counts each sign of a plan as `plan`: a run of `superpowers:writing-plans`, a call
of `ExitPlanMode`, or a `Write` of a plan file. `consult` counts each call to the agent of the
`advisor` plugin, and `built_in` counts each call to the advisor of Claude Code, which that plugin
replaces. A session with a plan and neither one is a reason to read it, because rule 8 of
`plugins/delegation/guides/delegation-core.md` asks for a consultation on a non-trivial plan. The
check cannot tell a trivial plan, so its flag can be a false alarm. It also cannot see a plan that
Claude wrote only in a reply, or one that a fork wrote. The reply of the advisor is in the transcript
of the subagent, so these counts appear there. Text before a tool call is a note, not a reply.
`context session` counts a reply that quotes the token of the hook. `context brief only` counts one
that got no context, and `context wrong token` one that quotes another token. With `context brief
only` or `context wrong token`, the hook can be broken. `verdict` counts each verdict, and `verdict
none` counts a reply with no verdict. No count shows whether Claude acted on the advice.

Each record keeps the model of the session, which is the model of its first reply. `--by-model` adds
the model to each row, so a reader can see whether a guide still fits a new model. An older record
has no model, and it counts as `unknown`.

Each record keeps the date that a session started. `--split DATE` reports the sessions before that
date and the sessions from that date in two rows, so a reader can compare the sessions before and
after a guide change. A record that holds only a month goes to its own row when the date splits
that month.

A fork transcript copies its parent's history up to the call that started it. The audit cuts that
history off, so the parent's events count once.

Transcripts hold client text. So the audit prints to the terminal, and it writes counts only to
the totals file, never text from a transcript. Claude Code deletes a transcript after about 30
days, so one run sees only part of a month. Each run appends the counts of every session it can
read, keyed by session ID. The report rebuilds each month from the union of all runs, and the
newest record of a session wins, so no session counts twice. A change to a check therefore
corrects a record only while its transcript exists. A record of a deleted transcript keeps the
counts of the version that wrote it. The environment variable
`SESSION_AUDIT_TOTALS` names another totals file, which the tests use.

A line that is not JSON, and a user or assistant event with no `message`, add 1 to the skipped
count and stop nothing. Only user and assistant events need a `message`, so the audit checks only
those. A transcript that cannot be opened is listed, and the run goes on.
"""

import argparse
import importlib.util
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from types import ModuleType

DEFAULT_PROJECTS = Path.home() / ".claude" / "projects"
DEFAULT_TOTALS = Path.home() / ".claude" / "session-audit" / "totals.jsonl"
TOTALS_VARIABLE = "SESSION_AUDIT_TOTALS"

GUARD_HOOK = Path(__file__).resolve().parent.parent / "plugins" / "git-guard" / "hooks" / "block-unsafe-commands.py"
GUIDE_HOOK = Path(__file__).resolve().parent.parent / "plugins" / "accessibility" / "hooks" / "guide-hook.py"
HOOK_ERROR = "PreToolUse:Bash hook error"
GUARD_BLOCK = "BLOCKED: that git subcommand"

TEST_FILE = re.compile(r"^(?:test_.*\.py|.*_test\.py|conftest\.py|.*\.(?:test|spec)\.(?:tsx?|jsx?|mjs))$")
# Each name is the key in the report. A call pattern must not follow a word character, so `patch(`
# does not match `dispatch(`, and `cast(` does not match `broadcast(`.
TEST_PATTERNS = {
    "MagicMock": re.compile(r"MagicMock"),
    "patch(": re.compile(r"(?<!\w)patch\("),
    "vi.mock": re.compile(r"\bvi\.mock\b"),
    "cast(": re.compile(r"(?<!\w)cast\("),
    "type: ignore": re.compile(r"type:\s*ignore"),
    "noqa": re.compile(r"\bnoqa\b"),
    "as unknown as": re.compile(r"\bas unknown as\b"),
}

# A user prompt counts as a bug prompt when it holds one of these words.
BUG_WORDS = re.compile(
    r"\b(?:bugs?|broken|breaks?|crash(?:es|ed)?|debug|errors?|fail(?:s|ed|ing|ure)?|hangs?|leaks?|mismatch|regression|wrong)\b",
    re.IGNORECASE,
)
# A clone has `debugging/guides/`, and a marketplace install has a version folder between them.
DEBUG_GUIDE = re.compile(r"debugging/(?:[^/]+/)?guides/debugging(?:-core)?\.md$")
# A Markdown table row whose first cell is `Hypothesis`, after an optional `#` cell. The word can be
# plural, bold or in backticks, because a model copies the backticks of the core guide.
TABLE_HEADER = re.compile(r"^\s*\|(?:\s*#\s*\|)?\s*[*`]*Hypothes[ie]s[*`]*\s*\|", re.MULTILINE)
# A subagent brief that asks for judgment, which rule 1 of
# `plugins/delegation/guides/delegation-core.md` gives to a fork. The verb must open a sentence or a
# list item and take an object, as in "Decide whether" or "Plan the". A bare word would match
# document labels, such as "Design:" or "the plan", in briefs that only implement. This form misses
# a judgment brief phrased as a question, so a count is a lower bound and a reason to read.
JUDGMENT_ASK = re.compile(
    r"(?:^|[.!?:]\s+)(?:[-*]\s+|\d+\.\s+)?(?:plan|design|decide|propose|recommend|choose|pick)\s+"
    r"(?:the|a|an|how|which|what|whether|one|between)\b",
    re.IGNORECASE | re.MULTILINE,
)
# The delegation core sends each non-trivial plan to the advisor, and the `advisor` check counts that.
ADVISOR_AGENT = "advisor:advisor"
# These agents only read, so a judgment word in their brief names what to report, such as the
# recommendations of an article, not a decision to make.
READ_ONLY_AGENTS = frozenset({"web-fetch", "Explore", "claude-code-guide", ADVISOR_AGENT})
PLANNING_SKILL = "superpowers:writing-plans"
PLAN_FILE = re.compile(r"(?:/|^)plans/[^/]+\.md$|(?:[-_/]|^)plan\.md$", re.IGNORECASE)
# The first line of a reply of the advisor, and its verdict. `agents/advisor.md` of the plugin asks for both.
ADVISOR_CONTEXT = re.compile(r"\W*Context: (?:session\W+(?P<token>[0-9a-f]{8})\b|brief only)")
ADVISOR_VERDICT = re.compile(r"Verdict:\W{0,8}(proceed with changes|proceed|reconsider)\b", re.IGNORECASE)
# The line that `context-hook.py` of the plugin adds to the context of the advisor.
ADVISOR_TOKEN = re.compile(r"^Context token: ([0-9a-f]{8})$", re.MULTILINE)
# An agent instruction file addresses a model, and the prose gate skips it. A file under `.claude/`
# is a memory or a setting, and a file under a temp folder is a draft that the gate reads from stdin.
NOT_A_DOC = re.compile(r"(?:^|/)(?:CLAUDE|AGENTS|GEMINI)\.md$|/\.claude/|^/(?:private/)?tmp/")
# The gate script, and not its test file `test_check_prose.py`.
# A gate run names the script as the program, or as the target of `uv run` or `python`. A `grep` or a
# `cat` of the script reads it, and does not run it.
GATE_SCRIPT = re.compile(r"(?:^|[;&|(]\s*|\b(?:uv run|python3?)\b[^;&|\n]*?\s)[\"']?(?:[^\s\"']*/)?check_prose\.py\b")
GATE_SKILL = "writing:prose-gate"
PAGE_CHANGE_SIGNS = {
    "page_change": re.compile(r"\bhistory\.pushState\(|\b(?:popstate|hashchange)\b"),
    "focus_move": re.compile(r"\.focus\("),
    "page_title": re.compile(r"\bdocument\.title\s*=(?!=)|<title\b"),
}
# The `<title>` of an icon is not the title of the page.
SVG = re.compile(r"<svg\b.*?</svg>", re.DOTALL)
# A code review ends its reply with a fenced JSON array of findings.
FINDINGS_BLOCK = re.compile(r"```json\s*(\[.*?\])\s*```", re.DOTALL)
# Text that Claude Code adds to a prompt, which the user did not type.
ADDED_TEXT = re.compile(r"<system-reminder>.*?</system-reminder>", re.DOTALL)

type Event = dict[str, object]


@dataclass(frozen=True)
class Check:
    """`start` returns the function that counts the events of one session, so a check can keep state for a session."""

    start: Callable[[], Callable[[Event], Counter[str]]]
    flagged: Callable[[Counter[str]], bool]


@dataclass(frozen=True)
class SessionResult:
    started: str
    skipped: int
    counts: dict[str, Counter[str]] = field(default_factory=dict)
    model: str = "unknown"

    @property
    def month(self) -> str:
        return self.started[:7] or "unknown"

    @property
    def day(self) -> str:
        """Return the start date, or an empty string for a record that holds only a month."""
        return self.started[:10] if len(self.started) >= 10 else ""


@dataclass
class KeyTotal:
    sessions: int = 0
    count: int = 0


@dataclass
class MonthTotals:
    sessions: int = 0
    skipped: int = 0
    checks: dict[str, dict[str, KeyTotal]] = field(default_factory=dict)


def tool_uses(event: Event) -> Iterator[tuple[str, dict[str, object]]]:
    """Yield the name and input of each tool call in an assistant event."""
    if event.get("type") != "assistant":
        return
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return
    for block in content:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            name, tool_input = block.get("name"), block.get("input")
            if isinstance(name, str) and isinstance(tool_input, dict):
                yield name, tool_input


def added_lines(name: str, tool_input: dict[str, object]) -> list[str]:
    """Return the lines that a Write, Edit or MultiEdit call adds.

    The transcript does not hold the file that a Write replaces, so every line of a Write counts as
    added. A count from a Write is an upper bound.
    """
    if name == "Write":
        content = tool_input.get("content")
        return content.splitlines() if isinstance(content, str) else []
    pairs: list[object] = [tool_input] if name == "Edit" else []
    if name == "MultiEdit" and isinstance(tool_input.get("edits"), list):
        pairs = tool_input["edits"]
    lines: list[str] = []
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        old, new = pair.get("old_string"), pair.get("new_string")
        if isinstance(new, str):
            before = set(old.splitlines()) if isinstance(old, str) else set()
            lines.extend(line for line in new.splitlines() if line not in before)
    return lines


def tests_check(event: Event) -> Counter[str]:
    """Count test-file edits, and their added lines that hold a pattern from `TEST_PATTERNS`."""
    counts: Counter[str] = Counter()
    for name, tool_input in tool_uses(event):
        path = tool_input.get("file_path")
        if name not in {"Write", "Edit", "MultiEdit"} or not isinstance(path, str):
            continue
        if not TEST_FILE.match(Path(path).name):
            continue
        counts["edited"] += 1
        for line in added_lines(name, tool_input):
            hits = [name for name, pattern in TEST_PATTERNS.items() if pattern.search(line)]
            counts.update(hits)
            counts["flagged"] += bool(hits)
    return counts


def message_texts(event: Event, kind: str) -> Iterator[str]:
    """Yield the text of an event of *kind*: a string content, or each `text` block of a list content."""
    message = event.get("message")
    if event.get("type") != kind or not isinstance(message, dict):
        return
    content = message.get("content")
    if isinstance(content, str):
        yield content
    elif isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str):
                yield block["text"]


def typed_prompt(event: Event) -> str:
    """Return the text that the user typed in a user event, or an empty string for an event that Claude Code made.

    A subagent's prompt is a brief that Claude wrote, and its events carry `isSidechain`. A prompt that
    the user typed has the origin kind `human` or no origin. Any other kind, such as
    `task-notification` for a background task's result, comes from Claude Code.
    """
    origin = event.get("origin")
    if origin is not None and not (isinstance(origin, dict) and origin.get("kind") == "human"):
        return ""
    if event.get("isMeta") or event.get("isCompactSummary") or event.get("isSidechain"):
        return ""
    texts = [ADDED_TEXT.sub("", text) for text in message_texts(event, "user")]
    return "\n".join(text for text in texts if not text.lstrip().startswith("<local-command"))


def debugging_check(event: Event) -> Counter[str]:
    """Count the signs that a session debugged, and the signs that it followed the debugging guide."""
    counts: Counter[str] = Counter()
    for name, tool_input in tool_uses(event):
        skill = tool_input.get("skill")
        counts["debug_skill"] += name == "Skill" and isinstance(skill, str) and skill.endswith("systematic-debugging")
        path = tool_input.get("file_path")
        counts["guide_read"] += name == "Read" and isinstance(path, str) and bool(DEBUG_GUIDE.search(path))
    counts["table"] += any(TABLE_HEADER.search(text) for text in message_texts(event, "assistant"))
    counts["bug_words"] += bool(BUG_WORDS.search(typed_prompt(event)))
    return +counts


def delegation_check(event: Event) -> Counter[str]:
    """Count each Agent call as a fork or a fresh subagent, and each fresh call whose brief asks for judgment.

    A call with no ``subagent_type`` starts the default agent, which is fresh. A call to the
    ``Plan`` agent counts as ``plan_agent`` and not as judgment, because rule 1 of the delegation
    core gives each competing plan to that agent. Each session with such a call is flagged, so a
    reader can check whether a plan missed a decision that the session settled.
    """
    counts: Counter[str] = Counter()
    for name, tool_input in tool_uses(event):
        if name != "Agent":
            continue
        kind = tool_input.get("subagent_type")
        if kind == "fork":
            counts["fork"] += 1
            continue
        counts["fresh"] += 1
        if kind == "Plan":
            counts["plan_agent"] += 1
            continue
        prompt = tool_input.get("prompt")
        asks = kind not in READ_ONLY_AGENTS and isinstance(prompt, str) and bool(JUDGMENT_ASK.search(prompt))
        counts["fresh_judgment"] += asks
    return +counts


def prose_check(event: Event) -> Counter[str]:
    """Count each edit of a Markdown document, and each run of the prose gate."""
    counts: Counter[str] = Counter()
    for name, tool_input in tool_uses(event):
        path = tool_input.get("file_path")
        if name in {"Write", "Edit", "MultiEdit"} and isinstance(path, str) and path.endswith(".md"):
            counts["doc_edit"] += not NOT_A_DOC.search(path)
        command = tool_input.get("command")
        counts["gate"] += name == "Bash" and isinstance(command, str) and bool(GATE_SCRIPT.search(command))
        counts["gate"] += name == "Skill" and tool_input.get("skill") == GATE_SKILL
    return +counts


def review_arrays(event: Event) -> Iterator[list[dict[str, object]]]:
    """Yield the findings of each review in an event: a `ReportFindings` call, or a JSON array at the end of a reply.

    A review with no finding ends with an empty array, so an empty array counts as a review. A
    non-empty array counts only when its items carry `failure_scenario`, the key of a review
    finding, so another JSON array in a reply does not count.
    """
    for name, tool_input in tool_uses(event):
        if name == "ReportFindings" and isinstance(tool_input.get("findings"), list):
            yield [item for item in tool_input["findings"] if isinstance(item, dict)]
    for text in message_texts(event, "assistant"):
        for block in FINDINGS_BLOCK.findall(text):
            try:
                items = json.loads(block)
            except json.JSONDecodeError:
                continue
            found = [item for item in items if isinstance(item, dict) and "failure_scenario" in item]
            if found or items == []:
                yield found


def reviews_check(event: Event) -> Counter[str]:
    """Count the reviews, their findings, and the findings on a Markdown file."""
    counts: Counter[str] = Counter()
    for found in review_arrays(event):
        counts["review"] += 1
        counts["findings"] += len(found)
        counts["doc_findings"] += sum(str(item.get("file", "")).endswith(".md") for item in found)
    return +counts


def load_hook(name: str, path: Path) -> ModuleType:
    """Load a hook script as a module, because the audit must judge a call by the same code as the hook."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GUARD = load_hook("git_guard_hook", GUARD_HOOK)
UI_GUIDE = load_hook("accessibility_guide_hook", GUIDE_HOOK)
GUARD_VERB = re.compile(rf"{GUARD.GIT}{GUARD.GLOBAL_OPTIONS}{GUARD.GAP}({'|'.join(GUARD.DENIED_FORMS)})(?![\w/-]|\.\w)")


def denied_verb(command: str) -> str:
    """Return the git verb that the guard denies in *command*, or an empty string if it permits the command."""
    return guard_verb(command) if "git" in command and GUARD.changes_git_state(command) else ""


def guard_verb(command: str) -> str:
    """Return the first denied verb in *command*. `other` means that only an argument looks like a denied verb."""
    # The temp-repo rule reads the disk of today. If it hides every verb, search the text without that rule.
    found = GUARD_VERB.search(GUARD.deniable_text(command)) or GUARD_VERB.search(GUARD.hide_permitted(GUARD.executable_text(command)))
    return found.group(1).split()[0] if found else "other"


def result_text(block: dict[str, object]) -> str:
    content = block.get("content")
    parts = content if isinstance(content, list) else [{"text": content}]
    return "\n".join(str(part.get("text") or "") for part in parts if isinstance(part, dict))


class GitGuardCounter:
    """Count what the `git-guard` hook does in one session. A result names only the ID of its call, so this check keeps state."""

    def __init__(self) -> None:
        self.commands: dict[str, str] = {}
        self.message_of: dict[str, object] = {}
        self.blocked_message: object = None

    def __call__(self, event: Event) -> Counter[str]:
        counts: Counter[str] = Counter()
        if typed_prompt(event):
            self.blocked_message = None
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(message, dict) or not isinstance(content, list):
            return counts
        for block in content:
            if not isinstance(block, dict):
                continue
            if event.get("type") == "assistant" and block.get("type") == "tool_use" and block.get("name") == "Bash":
                counts.update(self.call(block, message.get("id")))
            elif event.get("type") == "user" and block.get("type") == "tool_result":
                counts.update(self.result(block))
        return counts

    def call(self, block: dict[str, object], message_id: object) -> list[str]:
        tool_input = block.get("input")
        command = str(tool_input.get("command", "")) if isinstance(tool_input, dict) else ""
        call_id = str(block.get("id"))
        self.commands[call_id] = command
        self.message_of[call_id] = message_id
        # Claude wrote the calls of one message together, before it saw the block, so they are not a repeat.
        repeat = self.blocked_message is not None and message_id != self.blocked_message and denied_verb(command)
        return ["repeat"] if repeat else []

    def result(self, block: dict[str, object]) -> list[str]:
        call_id = str(block.get("tool_use_id"))
        command = self.commands.pop(call_id, None)
        if command is None:
            return []
        text = result_text(block)
        if block.get("is_error") and text.startswith(HOOK_ERROR):
            if GUARD_BLOCK not in text:
                return []
            self.blocked_message = self.message_of[call_id]
            return ["blocked", f"blocked {guard_verb(command)}"]
        # An error with no exit code means that a permission rule or the user refused the command.
        verb = denied_verb(command) if not block.get("is_error") or text.startswith("Exit code") else ""
        return ["ran", f"ran {verb}"] if verb else []


def edits_ui(name: str, tool_input: dict[str, object], cwd: str) -> bool:
    """Answer whether a call edits a UI file. The added lines judge a script, because the file can change after the session."""
    path = tool_input.get("file_path")
    if name not in {"Write", "Edit"} or not isinstance(path, str):
        return False
    if path.endswith(UI_GUIDE.SCRIPT_SUFFIXES):
        return not UI_GUIDE.in_skipped_folder(path, cwd) and UI_GUIDE.holds_ui_code("\n".join(added_lines(name, tool_input)))
    return UI_GUIDE.is_ui_path(path, cwd)


class AccessibilityCounter:
    """Count the UI edits of one session, what they do to a page change, and the guide loads. The order matters, so it keeps state."""

    def __init__(self) -> None:
        self.guided = False
        self.unguided_edits = 0

    def __call__(self, event: Event) -> Counter[str]:
        counts: Counter[str] = Counter()
        cwd = event.get("cwd")
        for name, tool_input in tool_uses(event):
            if not edits_ui(name, tool_input, cwd if isinstance(cwd, str) else ""):
                continue
            counts["ui_edit"] += 1
            self.unguided_edits += not self.guided
            added = SVG.sub("", "\n".join(added_lines(name, tool_input)))
            for key, pattern in PAGE_CHANGE_SIGNS.items():
                counts[key] += pattern.search(added) is not None
        attachment = event.get("attachment")
        if isinstance(attachment, dict) and attachment.get("type") == "hook_additional_context":
            content = attachment.get("content")
            texts = content if isinstance(content, list) else [content]
            if any(isinstance(text, str) and text.startswith(UI_GUIDE.GUIDE_HEADER) for text in texts):
                counts["guide_load"] += 1
                counts["guided_session"] += not self.guided
                counts["edit_before_guide"] += self.unguided_edits
                self.unguided_edits = 0
                self.guided = True
        return +counts


def accessibility_flag(counts: Counter[str]) -> bool:
    """Answer whether the guide did not load, or whether a page change lacks a part that the guide asks for."""
    unguided = counts["ui_edit"] > 0 and counts["guide_load"] == 0
    return unguided or (counts["page_change"] > 0 and not (counts["focus_move"] and counts["page_title"]))


def makes_plan(name: str, tool_input: dict[str, object]) -> bool:
    """Answer whether a call starts, writes or presents a plan."""
    if name == "Skill":
        return tool_input.get("skill") == PLANNING_SKILL
    path = tool_input.get("file_path")
    return name == "ExitPlanMode" or (name == "Write" and isinstance(path, str) and PLAN_FILE.search(path) is not None)


class AdvisorCounter:
    """Count the plans and the advice of one session. The token of the hook comes before the reply that quotes it, so it keeps state."""

    def __init__(self) -> None:
        self.tokens: set[str] = set()
        self.replies: set[str] = set()
        self.built_in: set[object] = set()

    def __call__(self, event: Event) -> Counter[str]:
        counts: Counter[str] = Counter()
        in_subagent = event.get("isSidechain") is True
        message = event.get("message")
        # Text that comes with a tool call is a note on the work, not the reply.
        texts = [] if isinstance(message, dict) and message.get("stop_reason") == "tool_use" else list(message_texts(event, "assistant"))
        for name, tool_input in tool_uses(event):
            counts["consult"] += name == "Agent" and tool_input.get("subagent_type") == ADVISOR_AGENT
            # A subagent reports to the main session and does not consult the advisor, so its plan is not a miss.
            counts["plan"] += not in_subagent and makes_plan(name, tool_input)
            if name == "SubagentHandback":
                texts.append(str(tool_input.get("message") or ""))
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "server_tool_use" and block.get("name") == "advisor":
                # A transcript can hold one call of the built-in advisor more than once.
                counts["built_in"] += block.get("id") not in self.built_in
                self.built_in.add(block.get("id"))
        attachment = event.get("attachment")
        if isinstance(attachment, dict) and attachment.get("type") == "hook_additional_context":
            added = attachment.get("content")
            for text in added if isinstance(added, list) else [added]:
                if isinstance(text, str) and text.startswith("Advisor context:"):
                    self.tokens.update(ADVISOR_TOKEN.findall(text))
        if in_subagent:
            for text in texts:
                counts.update(self.reply(text))
        return +counts

    def reply(self, text: str) -> list[str]:
        """Return the keys of one reply of the advisor. A reply that the transcript holds twice counts once."""
        opening = ADVISOR_CONTEXT.match(text)
        if opening is None or text.strip() in self.replies:
            return []
        self.replies.add(text.strip())
        found = ADVISOR_VERDICT.search(text)
        verdict = found[1].lower() if found else "none"
        token = opening["token"] or ""
        context = "session" if token in self.tokens else "wrong token" if token else "brief only"
        return [f"context {context}", f"verdict {verdict}"]


def reply_model(event: Event) -> str:
    """Return the model of a reply, or an empty string. Claude Code writes `<synthetic>` for a reply that no model wrote."""
    message = event.get("message")
    model = message.get("model") if event.get("type") == "assistant" and isinstance(message, dict) else None
    return model if isinstance(model, str) and model != "<synthetic>" else ""


CHECKS: dict[str, Check] = {
    "tests": Check(start=lambda: tests_check, flagged=lambda counts: counts["flagged"] > 0),
    "debugging": Check(start=lambda: debugging_check, flagged=lambda counts: counts["bug_words"] >= 2 and counts["table"] == 0),
    "delegation": Check(start=lambda: delegation_check, flagged=lambda counts: counts["fresh_judgment"] + counts["plan_agent"] > 0),
    "prose": Check(start=lambda: prose_check, flagged=lambda counts: counts["doc_edit"] > 0 and counts["gate"] == 0),
    "reviews": Check(start=lambda: reviews_check, flagged=lambda counts: counts["findings"] > 0 and counts["doc_findings"] == 0),
    "git-guard": Check(start=GitGuardCounter, flagged=lambda counts: counts["repeat"] + counts["ran"] > 0),
    "accessibility": Check(start=AccessibilityCounter, flagged=accessibility_flag),
    "advisor": Check(start=AdvisorCounter, flagged=lambda counts: counts["plan"] > 0 and counts["consult"] + counts["built_in"] == 0),
}


def audit_session(lines: Iterable[str], checks: Mapping[str, Check]) -> SessionResult:
    """Run each check over each event of one transcript."""
    started = ""
    model = ""
    skipped = 0
    counts: dict[str, Counter[str]] = {name: Counter() for name in checks}
    counters = {name: check.start() for name, check in checks.items()}
    for line in lines:
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            skipped += 1
            continue
        if not isinstance(event, dict):
            skipped += 1
            continue
        if event.get("type") in {"user", "assistant"} and "message" not in event:
            skipped += 1
            continue
        stamp = event.get("timestamp")
        if not started and isinstance(stamp, str):
            started = stamp
        model = model or reply_model(event)
        for name, count in counters.items():
            counts[name].update(count(event))
    return SessionResult(started=started, skipped=skipped, counts=counts, model=model or "unknown")


def transcripts(projects: Path) -> Iterator[tuple[str, Path]]:
    """Yield the session ID and path of each transcript. A subagent's ID is `<session>/<agent>`."""
    for path in sorted(projects.glob("*/*.jsonl")):
        yield path.stem, path
    for path in sorted(projects.glob("*/*/subagents/*.jsonl")):
        yield f"{path.parent.parent.name}/{path.stem}", path


def fork_spawn_id(path: Path) -> str:
    """Return the ID of the call that started a fork transcript, or an empty string for any other transcript.

    Claude Code writes `<agent>.meta.json` beside a subagent transcript. A fork has `isFork`, and
    `toolUseId` names the parent's Agent call that started it.
    """
    try:
        meta = json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))
    except OSError, ValueError:
        return ""
    spawn = meta.get("toolUseId") if isinstance(meta, dict) and meta.get("isFork") is True else None
    return spawn if isinstance(spawn, str) else ""


def after_spawn(lines: list[str], spawn_id: str) -> list[str] | None:
    """Return the lines after the event that holds the call *spawn_id*, or None when no event holds it.

    A fork transcript copies its parent's history up to and including the call that started it,
    and the parent's transcript counts that history already.
    """
    for index, line in enumerate(lines):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        message = event.get("message") if isinstance(event, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list) and any(isinstance(block, dict) and block.get("id") == spawn_id for block in content):
            return lines[index + 1 :]
    return None


def audit_projects(
    projects: Path, checks: Mapping[str, Check], unreadable: list[str], uncut: list[str] | None = None
) -> Iterator[tuple[str, SessionResult]]:
    """Audit each transcript under *projects*. Add the ID of each file that cannot be read to *unreadable*.

    A transcript is read one line at a time, except a fork transcript, which is read whole so that
    the history it copies from its parent can be cut off. A fork with no spawn call keeps every line,
    and its ID goes to *uncut*. A drop of the whole session would lose its own counts, so the audit
    counts the copied history twice and reports that.
    """
    for session_id, path in transcripts(projects):
        spawn_id = fork_spawn_id(path)
        try:
            with path.open(encoding="utf-8", errors="replace") as handle:
                lines: Iterable[str] = handle
                if spawn_id:
                    every = handle.readlines()
                    cut = after_spawn(every, spawn_id)
                    if cut is None and uncut is not None:
                        uncut.append(session_id)
                    lines = every if cut is None else cut
                result = audit_session(lines, checks)
        except OSError:
            unreadable.append(session_id)
            continue
        yield session_id, result


def record(sessions: Mapping[str, SessionResult], totals: Path) -> None:
    """Append one line with the counts of each session to *totals*. The line holds no text from a transcript."""
    totals.parent.mkdir(parents=True, exist_ok=True)
    entries = {
        session_id: {
            "month": result.month,
            "day": result.day,
            "model": result.model,
            "skipped": result.skipped,
            "counts": {name: dict(counts) for name, counts in result.counts.items()},
        }
        for session_id, result in sessions.items()
    }
    with totals.open("a+", encoding="utf-8") as handle:
        # An interrupted run can leave a last line with no newline. Without this newline, the new
        # line would join the broken one, and the reader would drop both.
        if handle.tell() > 0:
            handle.seek(handle.tell() - 1)
            if handle.read(1) != "\n":
                handle.write("\n")
        handle.write(json.dumps({"run": datetime.now(UTC).isoformat(), "sessions": entries}) + "\n")


def recorded_sessions(totals: Path) -> dict[str, SessionResult]:
    """Read every run in *totals*. A later record of a session replaces an earlier one. A damaged line is ignored."""
    sessions: dict[str, SessionResult] = {}
    if not totals.is_file():
        return sessions
    with totals.open(encoding="utf-8") as handle:
        for line in handle:
            try:
                entries = json.loads(line)["sessions"]
                for session_id, entry in entries.items():
                    counts = {name: Counter(values) for name, values in entry["counts"].items()}
                    started = entry.get("day") or entry["month"]
                    sessions[session_id] = SessionResult(
                        started=started, skipped=entry["skipped"], counts=counts, model=entry.get("model", "unknown")
                    )
            except ValueError, KeyError, TypeError, AttributeError:
                continue
    return sessions


def period(result: SessionResult, split: str) -> str:
    """Name the row of *result*: its month, or the side of the *split* date that it falls on."""
    if not split:
        return result.month
    if result.month == "unknown":
        return result.month
    if result.day:
        return f"before {split}" if result.day < split else f"from {split}"
    if result.month == split[:7]:
        return f"{result.month}, no date"
    return f"before {split}" if result.month < split[:7] else f"from {split}"


def monthly(results: Iterable[SessionResult], split: str = "", by_model: bool = False) -> dict[str, MonthTotals]:
    """Sum the sessions for each month, or for each side of *split*, and for each model if *by_model*.

    For each key of a check, count the sessions above 0 and the sum.
    """
    months: dict[str, MonthTotals] = {}
    for result in results:
        row = f"{period(result, split)} {result.model}" if by_model else period(result, split)
        month = months.setdefault(row, MonthTotals())
        month.sessions += 1
        month.skipped += result.skipped
        for name, counts in result.counts.items():
            check = month.checks.setdefault(name, {})
            for key, value in counts.items():
                total = check.setdefault(key, KeyTotal())
                total.sessions += value > 0
                total.count += value
    return dict(sorted(months.items()))


def report(months: Mapping[str, MonthTotals], checks: Iterable[str]) -> str:
    """Return one Markdown table for each check. A cell holds the sessions, then the count."""
    out: list[str] = []
    for name in checks:
        keys = sorted({key for month in months.values() for key in month.checks.get(name, {})})
        out.append(f"## {name}\n\nEach cell is sessions / count.\n")
        out.append("| " + " | ".join(["Period", "Sessions", "Skipped", *(f"`{key}`" for key in keys)]) + " |")
        out.append("|" + " --- |" * (len(keys) + 3))
        for month_name, month in months.items():
            check = month.checks.get(name, {})
            cells = [f"{check[key].sessions} / {check[key].count}" if key in check else "0 / 0" for key in keys]
            out.append("| " + " | ".join([month_name, str(month.sessions), str(month.skipped), *cells]) + " |")
        out.append("")
    return "\n".join(out)


def totals_path() -> Path:
    named = os.environ.get(TOTALS_VARIABLE)
    return Path(named) if named else DEFAULT_TOTALS


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--projects", type=Path, default=DEFAULT_PROJECTS, help="the folder of transcripts")
    parser.add_argument(
        "--sessions", action="store_true", help="also print the check name, start date and ID of each flagged session, newest first"
    )
    parser.add_argument("--split", type=date.fromisoformat, help="report the sessions before and from this date (YYYY-MM-DD), not by month")
    parser.add_argument("--by-model", action="store_true", help="give each model its own row")
    args = parser.parse_args(argv)
    unreadable: list[str] = []
    uncut: list[str] = []
    current = dict(audit_projects(args.projects, CHECKS, unreadable, uncut))
    if not current:
        print(f"No transcript found under {args.projects}. Nothing was recorded.", file=sys.stderr)
        return 1
    if args.sessions:
        for name, check in CHECKS.items():
            for session_id, result in sorted(current.items(), key=lambda item: item[1].started, reverse=True):
                if check.flagged(result.counts[name]):
                    print(f"{name} {result.day or 'unknown'} {session_id}")
    totals = totals_path()
    record(current, totals)
    split = args.split.isoformat() if args.split else ""
    print(report(monthly(recorded_sessions(totals).values(), split, args.by_model), CHECKS))
    for session_id in unreadable:
        print(f"Could not read the transcript of session {session_id}.")
    for session_id in uncut:
        print(f"Fork {session_id} has no spawn call, so its copied history counts twice.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
