#!/usr/bin/env python3
"""Read the Claude Code transcripts, and keep each draft that Claude wrote with the text the user sent.

The transcript format is internal to Claude Code, and a release can change it without notice. So
this script skips each record type that it does not know, and it reports a file that it cannot
read instead of failing the run.

Run: extract_feedback.py [--projects DIR] [--store DIR] {extract,pending,classify,labels,done}
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "lib"))
from bodies import BODY_FILE, BODY_FLAG, HEREDOC, LINE_CONTINUATION, prepare, unquote  # noqa: E402
from feedback_store import Record, Store, one_line, same_text  # noqa: E402

__all__ = ["Record", "main"]

# The user types this prefix before the text that they sent for a draft.
SENT = "SENT>"
# A draft in a transcript can end with this request to the user. The line is no part of the message.
PASTE_BACK = re.compile(r"^[`*_ ]*Paste the sent version after SENT> so the writing review can learn\.[`*_ ]*\s*\Z", re.MULTILINE)
PASTE_TAG = re.compile(r"</?pasted_content\b[^>]*>")
# A PR or issue description. A comment and a review are messages, and they are out of scope.
PR_WRITE = re.compile(r"\bgh\s+(?:pr|issue)\s+(?:create|edit)\b")
PR_URL = re.compile(r"https://github\.com/[^\s/]+/[^\s/]+/(?:pull|issues)/\d+")
HARNESS_PREFIXES = ("<command-", "<local-command", "<system-reminder", "<task-notification")
# A plain shell assignment at the start of a statement, such as `S=/tmp/x;`, and a variable use.
ASSIGNMENT = re.compile(r"(?:^|[;&|\n])\s*([A-Za-z_][A-Za-z0-9_]*)=(\"[^\"]*\"|'[^']*'|[^\s;&|]+)")
VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
# A heredoc body leaves its statement as this mark, so a statement split cannot cut inside it.
HEREDOC_MARK = re.compile(r"\x00(\d+)\x00")
# A redirect into a file. The lookbehind skips `2>`, `&>` and the second mark of `>>`.
REDIRECT = re.compile(r"(?<![<>&\d])(>>?)\s*(\"[^\"]+\"|'[^']+'|[^\s;&|<>()\x00]+)")
IN_PLACE = re.compile(r"(?:^|\s)-[A-Za-z0-9]*i")
# A Jira key in brackets gets a link definition with an `atlOrigin` parameter after the PR opens.
# Claude did not write that line, so the final drops it.
JIRA_LINK = re.compile(r"^\[[A-Z][A-Z0-9]*-\d+\]:[ \t]*https?://\S*atlOrigin=\S*[ \t]*(?:\n|$)", re.MULTILINE)
# A reply that holds a message draft often wraps it: a note before it, a quote or a fence around it,
# and a note after it. The draft is the part of the reply that is most like the sent text.
FENCE = re.compile(r"^```[^\n]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
RULE_LINE = re.compile(r"^-{3,}[ \t]*$", re.MULTILINE)
QUOTE_LINE = re.compile(r"^[ \t]*>[ \t]?")
# A Markdown quote runs to the next blank line, so a lazy continuation line with no mark is part of it.
QUOTE = re.compile(r"^[ \t]*>[^\n]*(?:\n[ \t]*[^\s][^\n]*)*", re.MULTILINE)
# Below this similarity, the sent text answers something else, such as a message that the user
# wrote without a draft. A real edit keeps most of the words of its draft in order, and a different
# message keeps almost none, so the floor sits far from both.
MATCH_FLOOR = 0.3

Event = dict[str, object]
# The time of the event that a skip comes from, and the line that reports it.
Skip = tuple[str, str]


def projects_dir() -> Path:
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(config) if config else Path.home() / ".claude") / "projects"


def transcripts(root: Path) -> list[Path]:
    """List each transcript under *root*. A subagent drafts nothing that the user sends, so its transcript drops out."""
    return sorted(path for path in root.rglob("*.jsonl") if "subagents" not in path.relative_to(root).parts)


def read_events(path: Path) -> list[Event]:
    """Read the user and assistant records of one transcript. Raise OSError if the file is unreadable."""
    events: list[Event] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") in {"user", "assistant"}:
            events.append(event)
    return events


def text_of(event: Event) -> str:
    """Return the text blocks of *event*. A record of only tool calls, tool results, or thinking has none."""
    message = event.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = [block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"]
    return "\n".join(str(part) for part in parts)


def sent_text(event: Event) -> str | None:
    """Return the final in a user record whose first line that is not blank starts with SENT>."""
    if event.get("type") != "user" or event.get("isMeta"):
        return None
    lines = [line for line in PASTE_TAG.sub("", text_of(event)).splitlines() if line.strip()]
    if not lines or not lines[0].lstrip().startswith(SENT):
        return None
    lines[0] = lines[0].lstrip()[len(SENT) :]
    return "\n".join(lines).strip()


def user_request(event: Event) -> str:
    """Return the text of a request that the user typed.

    The harness also writes user records: a meta record, a compaction summary, a slash command, its
    output, a system reminder, and a task notification. None of them is a request, and a summary
    holds text that Claude wrote.
    """
    if event.get("type") != "user" or event.get("isMeta") or event.get("isCompactSummary"):
        return ""
    text = text_of(event).strip()
    return "" if text.startswith(HARNESS_PREFIXES) else text


def similarity(first: str, second: str) -> float:
    """Return the share of words that two texts hold in the same order, from 0 to 1."""
    return SequenceMatcher(None, first.split(), second.split(), autojunk=False).ratio()


def unquoted(region: str) -> str:
    """Return the text of one Markdown quote, with no quote marks and no paste-back line."""
    return PASTE_BACK.sub("", "\n".join(QUOTE_LINE.sub("", line, count=1) for line in region.splitlines())).strip()


def without_quotes_of(reply: str, asked: str) -> str:
    """Return *reply* without each quote that repeats the text of *asked*.

    A quote inside a fence stays, because the fence holds a draft, and a draft can quote a message
    that the user pasted.
    """
    requests = one_line(asked)
    fences = [match.span() for match in FENCE.finditer(reply)]

    def keep(match: re.Match[str]) -> str:
        fenced = any(start <= match.start() < end for start, end in fences)
        return match.group(0) if fenced or one_line(unquoted(match.group(0))) not in requests else ""

    return QUOTE.sub(keep, reply)


def draft_in(reply: str, final: str, asked: str) -> tuple[str, float]:
    """Return the part of *reply* that is most like *final*, and its similarity.

    *asked* is the text of the earlier requests. A quote that repeats it is the user's own text, so
    it leaves the reply first. Any other text that repeats a request can be a draft, because a draft
    that only cuts words repeats the words that it keeps.

    The candidates are the rest of the reply, each fenced block, the text between the first and the
    last `---` line, and each quote. The paste-back line leaves each candidate, not the reply,
    because a quote or a fence can hold it.
    """
    reply = without_quotes_of(reply, asked)
    candidates = [reply, *FENCE.findall(reply), *(unquoted(match.group(0)) for match in QUOTE.finditer(reply))]
    rules = list(RULE_LINE.finditer(reply))
    if len(rules) >= 2:
        candidates.append(reply[rules[0].end() : rules[-1].start()])
    drafts = [PASTE_BACK.sub("", candidate).strip() for candidate in candidates]
    best = max(drafts, key=lambda draft: similarity(draft, final))
    return best, similarity(best, final) if best else 0.0


def message_pairs(events: list[Event]) -> tuple[list[Record], list[Skip]]:
    """Pair each SENT> final with the reply that is most like it since the previous final.

    Claude often answers another question between the draft and the final, and the user can send an
    early version of a draft, so the latest reply is not always the draft. The requests start at the
    first reply that is like the final, because the user often asks for several revisions. A final
    that is like no reply gives a line for the report and no record.
    """
    pairs: list[Record] = []
    skipped: list[Skip] = []
    # The replies and the requests since the last final, for each session.
    since: dict[object, list[Event]] = {}
    for event in events:
        session = event.get("sessionId")
        final = sent_text(event)
        if final is None:
            since.setdefault(session, []).append(event)
            continue
        earlier = since.pop(session, [])
        drafts: list[tuple[int, str, float]] = []
        asked = ""
        for index, other in enumerate(earlier):
            asked += user_request(other) + "\n"
            if other.get("type") == "assistant" and (reply := text_of(other)):
                drafts.append((index, *draft_in(reply, final, asked)))
        alike = [found for found in drafts if found[2] >= MATCH_FLOOR]
        if not alike:
            score = max((found[2] for found in drafts), default=0.0)
            line = f"skipped: the SENT> text in {session} is not like a reply before it (similarity {score:.2f})"
            skipped.append((str(event.get("timestamp", "")), line))
            continue
        # If two replies are equally like the final, the later one is the draft.
        start, draft, _ = max(alike, key=lambda found: (found[2], found[0]))
        if same_text(draft, final):
            continue
        draft_event = earlier[start]
        requests = [text for other in earlier[alike[0][0] + 1 :] if (text := user_request(other))]
        pairs.append(
            Record(
                id=Record.make_id(str(session), str(draft_event.get("uuid"))),
                kind="message",
                session=str(session),
                timestamp=str(draft_event.get("timestamp", "")),
                cwd=str(draft_event.get("cwd", "")),
                draft=draft,
                final=final,
                requests=requests,
            )
        )
    return pairs, skipped


@dataclass(frozen=True)
class Call:
    """One tool call that ran, with its result."""

    index: int
    event: Event
    name: str
    tool_input: dict[str, object]
    result: str


def calls(events: list[Event]) -> list[Call]:
    """Return each tool call whose result shows no error. A call that a hook denied did not run."""
    results: dict[str, tuple[bool, str]] = {}
    for event in events:
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                results[str(block.get("tool_use_id"))] = (block.get("is_error") is True, result_text(block))
    found: list[Call] = []
    for index, event in enumerate(events):
        if event.get("type") != "assistant":
            continue
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            error, text = results.get(str(block.get("id")), (True, ""))
            tool_input = block.get("input")
            if not error and isinstance(tool_input, dict):
                found.append(Call(index, event, str(block.get("name")), tool_input, text))
    return found


def result_text(block: dict[str, object]) -> str:
    content = block.get("content")
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content or "")


@dataclass(frozen=True)
class Statement:
    """One shell statement of a Bash command.

    `heredocs` holds the heredoc bodies of the statement. `piped` holds the heredoc bodies of the
    statement before a `|`, which reach this statement as its standard input.
    """

    text: str
    heredocs: list[str]
    piped: list[str]


def split_command(command: str) -> list[Statement]:
    """Split *command* at each `;`, `&`, `&&`, `||`, `|` and newline that no quote holds.

    Each heredoc body leaves the text first, so its lines never split a statement, and a flag
    quoted inside a body never reads as a real flag. A `#` comment leaves the text too, so an
    apostrophe in a comment opens no quote.
    """
    bodies: list[str] = []
    text = ""
    position = 0
    for match in HEREDOC.finditer(command):
        if match.start() < position:
            continue  # A heredoc mark inside an earlier body is text.
        rest = command[match.end() :]
        line_end = rest.find("\n")
        if line_end < 0:
            continue
        closer = re.search(r"^\s*" + re.escape(match.group(2)) + r"\s*$", rest[line_end + 1 :], re.MULTILINE)
        body_end = line_end + 1 + (closer.start() if closer else len(rest) - line_end - 1)
        stop = match.end() + (line_end + 1 + closer.end() if closer else len(rest))
        bodies.append(rest[line_end + 1 : body_end])
        # The rest of the opening line, such as `> body.md`, stays in the statement.
        text += command[position : match.start()] + f" \x00{len(bodies) - 1}\x00 " + rest[:line_end]
        position = stop
    text = LINE_CONTINUATION.sub(r"\1 ", text + command[position:])
    # Each part is the text of one statement and the separator after it.
    parts: list[tuple[str, str]] = []
    quote = ""
    start = 0
    index = 0
    while index < len(text):
        char = text[index]
        pair = text[index : index + 2]
        if quote:
            if char == "\\" and quote == '"':
                index += 1
            elif char == quote:
                quote = ""
        elif char == "\\":
            index += 1
        elif char in "\"'":
            quote = char
        elif char == "#" and (index == 0 or text[index - 1] in " \t\n;&|("):
            parts.append((text[start:index], ";"))
            end = text.find("\n", index)
            index = start = len(text) if end < 0 else end
            continue
        elif pair in {"&&", "||"} or char in ";\n|" or (char == "&" and text[index - 1 : index] not in {">", "<"} and pair != "&>"):
            separator = pair if pair in {"&&", "||"} else char
            parts.append((text[start:index], separator))
            index += len(separator)
            start = index
            continue
        index += 1
    parts.append((text[start:], ";"))
    statements: list[Statement] = []
    previous: tuple[list[str], str] = ([], ";")
    for part, separator in parts:
        heredocs = [bodies[int(mark)] for mark in HEREDOC_MARK.findall(part)]
        if part.strip():
            statements.append(Statement(part.strip(), heredocs, previous[0] if previous[1] == "|" else []))
        previous = (heredocs, separator)
    return statements


def resolve(value: str, command: str, cwd: str) -> str:
    """Return the absolute path that a shell word names, with each plain variable of *command* expanded.

    Only `~` and `~/` expand. `Path.expanduser` raises on `~name` for a user that does not exist, and
    a shell word in a transcript can be any text.
    """
    path = Path(expand_variables(unquote(value), command))
    if path.parts and path.parts[0] == "~":
        path = path.expanduser()
    return str(path if path.is_absolute() else Path(cwd) / path)


def track_bash_write(statement: Statement, command: str, cwd: str, written: dict[str, str]) -> str:
    """Apply the file writes of one statement to *written*, and return the working directory after it.

    A heredoc into `cat` or `tee` and a `cp` or `mv` of a known file give text that the transcript
    holds. Any other write, such as `sed -i` or a redirect of a program's output, gives text that the
    transcript does not hold, so the file drops out. A later body that names the file is then a
    reported skip, not a stale draft.
    """
    try:
        words = shlex.split(statement.text)
    except ValueError:  # An unclosed quote. The plain split still finds the head word.
        words = statement.text.split()
    if not words:
        return cwd
    head = words[0]
    if head == "cd" and len(words) == 2:
        return resolve(words[1], command, cwd)
    targets = [(mark, resolve(target, command, cwd)) for mark, target in REDIRECT.findall(statement.text)]
    if head == "tee":
        targets += [(">", resolve(word, command, cwd)) for word in words[1:] if not word.startswith(("-", ">", "\x00"))]
    # `cat <<EOF > f` writes its own heredoc. `cat <<EOF | tee f` writes the heredoc that it reads.
    source = statement.heredocs if head == "cat" else statement.heredocs or statement.piped if head == "tee" else []
    if source:
        for mark, path in targets:
            if mark == ">":
                written[path] = source[0]
            elif path in written:
                written[path] += source[0]
        return cwd
    arguments = [word for word in words[1:] if not word.startswith("-")]
    if head in {"cp", "mv"} and len(arguments) == 2:
        source, destination = (resolve(word, command, cwd) for word in arguments)
        if source in written:
            written[destination] = written[source]
        else:
            written.pop(destination, None)
        if head == "mv":
            written.pop(source, None)
        return cwd
    for _, path in targets:
        written.pop(path, None)
    if head in {"sed", "perl"} and IN_PLACE.search(statement.text):
        for word in arguments:
            written.pop(resolve(word, command, cwd), None)
    return cwd


def body_of(flag_value: str, statement: Statement, command: str, cwd: str, written: dict[str, str]) -> str | None:
    """Return the body that a flag names: the standard input for `-`, or the known text of the file."""
    if unquote(flag_value) == "-":
        stdin = statement.heredocs or statement.piped
        return stdin[0] if stdin else None
    return written.get(resolve(flag_value, command, cwd))


def expand_variables(value: str, command: str) -> str:
    """Expand each `$NAME` in *value* that a plain `NAME=value` assignment in *command* sets."""
    names = {match.group(1): unquote(match.group(2)) for match in ASSIGNMENT.finditer(command)}
    return VARIABLE.sub(lambda match: names.get(match.group(1) or match.group(2), match.group(0)), value)


def apply_edits(written: dict[str, str], tool_input: dict[str, object]) -> None:
    """Apply an `Edit` or a `MultiEdit` to the text of a written file.

    A body file can change after its `Write`, for example after the `gh` hook denies its body. If an
    edit does not match, the text of the file is unknown, so the file drops out and a later call that
    names it gives a reported skip.
    """
    path = str(tool_input.get("file_path"))
    if path not in written:
        return
    edits = tool_input.get("edits") if isinstance(tool_input.get("edits"), list) else [tool_input]
    text = written[path]
    for edit in edits if isinstance(edits, list) else []:
        old = str(edit.get("old_string", "")) if isinstance(edit, dict) else ""
        if not old or old not in text:
            del written[path]
            return
        new = str(edit.get("new_string", ""))
        text = text.replace(old, new) if edit.get("replace_all") else text.replace(old, new, 1)
    written[path] = text


def body_pairs(events: list[Event]) -> tuple[list[Record], list[Skip]]:
    """Pair the first PR or issue body for each target. Return the records and a line for each skipped call."""
    found: dict[str, tuple[Call, str]] = {}
    last: dict[str, int] = {}
    skipped: list[Skip] = []
    written: dict[str, str] = {}
    for call in calls(events):
        command = str(call.tool_input.get("command", ""))
        if call.name == "Write":
            written[str(call.tool_input.get("file_path"))] = str(call.tool_input.get("content", ""))
            continue
        if call.name in {"Edit", "MultiEdit"}:
            apply_edits(written, call.tool_input)
            continue
        if call.name != "Bash":
            continue
        # The statements run in order, so a body file that an earlier statement writes is known to
        # the statement that publishes it. Only the first statement that publishes a body counts.
        pair = None
        cwd = str(call.event.get("cwd", ""))
        for statement in split_command(command):
            if pair is None:
                pair = pr_body(call, statement, command, cwd, written)
            cwd = track_bash_write(statement, command, cwd, written)
        if pair is None:
            continue
        target, body = pair
        if body is None or not target:
            missing = "no body that the transcript holds" if body is None else "no target in the result"
            skipped.append(
                (
                    str(call.event.get("timestamp", "")),
                    f"skipped: {missing} for pr in {call.event.get('sessionId')}: {command.splitlines()[0][:200]}",
                )
            )
            continue
        found.setdefault(target, (call, prepare(body).strip()))
        last[target] = call.index
    records: list[Record] = []
    for target, (call, draft) in found.items():
        session = call.event.get("sessionId")
        between = [other for other in events[call.index + 1 : last[target]] if other.get("sessionId") == session]
        records.append(
            Record(
                id=Record.make_id(str(session), str(call.event.get("uuid"))),
                kind="pr",
                session=str(session),
                timestamp=str(call.event.get("timestamp", "")),
                cwd=str(call.event.get("cwd", "")),
                draft=draft,
                final="",
                requests=[text for other in between if (text := user_request(other))],
                target=target,
            )
        )
    return records, skipped


# The target of a published description, and its body.
Publication = tuple[str, str | None]


def pr_body(call: Call, statement: Statement, command: str, cwd: str, written: dict[str, str]) -> Publication | None:
    """Return the target and the body of a PR or issue write.

    An edit with no body, such as a label change, is no draft. Only the flags of the publishing
    statement count. In `gh pr review 7 --body-file r.md && gh pr edit 7 --add-label x`, the body
    belongs to the review, and the edit publishes no description.
    """
    if not PR_WRITE.search(statement.text):
        return None
    inline = [unquote(match.group(1)) for match in BODY_FLAG.finditer(statement.text)]
    files = [match.group(1) for match in BODY_FILE.finditer(statement.text)]
    if not (statement.heredocs or inline or files):
        return None
    if statement.heredocs or inline:
        body: str | None = (statement.heredocs + inline)[0]
    else:
        body = body_of(files[0], statement, command, cwd, written)
    url = PR_URL.search(call.result)
    return url.group(0) if url else "", body


Runner = Callable[[list[str], str | None], str]


def run_command(command: list[str], cwd: str | None) -> str:
    return subprocess.run(command, cwd=cwd, check=True, capture_output=True, text=True, timeout=120).stdout


def fetch_finals(store: Store, runner: Runner) -> list[str]:
    """Fill the final of each PR record that waits for one. Return a line for each failure.

    A PR final waits until the PR is merged or closed, because the user can still edit an open PR.
    """
    finals: dict[str, str] = {}
    failures: list[str] = []
    for record in store.records():
        if record.final or record.kind != "pr":
            continue
        cwd = record.cwd if Path(record.cwd).is_dir() else None
        try:
            noun = "issue" if "/issues/" in record.target else "pr"
            data = json.loads(runner(["gh", noun, "view", record.target, "--json", "body,state"], cwd))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            # The message of a failed command holds only its exit code. The last line of stderr says why.
            detail = error.stderr if isinstance(error, subprocess.CalledProcessError) else ""
            lines = (detail or "").strip().splitlines()
            failures.append(f"fetch failed for {record.target}: {lines[-1] if lines else error}")
            continue
        if data.get("state") in {"MERGED", "CLOSED"}:
            finals[record.id] = prepare(JIRA_LINK.sub("", str(data.get("body", "")))).strip()
    if finals:
        store.update_finals(finals)
    return failures


def after(timestamp: str, since: str) -> bool:
    """Answer whether *timestamp* comes after *since*. A time that does not parse counts as after."""
    try:
        return not since or datetime.fromisoformat(timestamp) > datetime.fromisoformat(since)
    except ValueError, TypeError:
        return True


def extract(projects: Path, store: Store, *, fetch: bool = False) -> None:
    messages: list[Record] = []
    # A skip makes no record, so each run finds it again. The review before reported a skip that
    # is older than it, so only a newer skip prints.
    since = store.last_review()
    # A PR can appear in several transcripts, and the store keeps the first draft for
    # each target. So the body records go to the store in time order, not in the order of the files.
    bodies: list[Record] = []
    for path in transcripts(projects):
        try:
            events = read_events(path)
        except (OSError, UnicodeDecodeError) as error:
            print(f"unreadable: {path} ({error})")
            continue
        found, body_skips = body_pairs(events)
        pairs, message_skips = message_pairs(events)
        for timestamp, line in body_skips + message_skips:
            if after(timestamp, since):
                print(line)
        bodies += found
        messages += pairs
    # One add for each kind, because each add takes the lock and reads the whole store.
    added = store.add(messages) + store.add(sorted(bodies, key=lambda record: record.timestamp))
    print(f"added {added}")
    if store.skipped_lines:
        print(f"records.jsonl holds {store.skipped_lines} lines that are not records. The store keeps them as they are.")
    if fetch:
        for line in fetch_finals(store, run_command):
            print(line)


def default_store() -> Path | None:
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    return Path(data) / "feedback" if data else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--projects", type=Path, default=None, help="the transcripts (default: the Claude Code projects)")
    parser.add_argument("--store", type=Path, default=None, help="the store (default: $CLAUDE_PLUGIN_DATA/feedback)")
    sub = parser.add_subparsers(dest="command", required=True)
    extract_parser = sub.add_parser("extract", help="write the new pairs to the store")
    extract_parser.add_argument("--fetch", action="store_true", help="fill the finals of PRs")
    sub.add_parser("pending", help="print each unclassified record as one JSON line")
    classify = sub.add_parser("classify", help="record the cause and the correction label of one record")
    classify.add_argument("id")
    classify.add_argument("cause")
    classify.add_argument("label")
    sub.add_parser("labels", help="print each label with the count of each cause")
    sub.add_parser("done", help="record the time of this review, once no record is pending")
    args = parser.parse_args(argv)

    root = args.store or default_store()
    if root is None:
        parser.error("CLAUDE_PLUGIN_DATA is not set, so give --store")
    store = Store(root)
    if args.command == "extract":
        extract(args.projects or projects_dir(), store, fetch=args.fetch)
    elif args.command == "pending":
        for record in store.unclassified():
            print(json.dumps(asdict(record)))
    elif args.command == "classify":
        store.classify(args.id, args.cause, args.label)
    elif args.command == "labels":
        for label, causes in sorted(store.labels().items()):
            print(f"{label}: " + ", ".join(f"{cause} {count}" for cause, count in causes.most_common()))
    else:
        waiting = len(store.unclassified())
        if waiting:
            print(f"{waiting} records are pending. Classify each one before done.")
            return 1
        store.mark_reviewed()
    return 0


if __name__ == "__main__":
    sys.exit(main())
