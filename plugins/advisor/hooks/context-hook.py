#!/usr/bin/env python3
"""SubagentStart hook. Gives the advisor the recent messages of the user and the transcript path.

A fresh subagent sees only the prompt of its caller, so a decision that the caller leaves out would
not reach the advisor. The messages of the user hold those decisions, so they fill the space first.
A short reply such as "yes" means nothing alone, so each message carries the end of the reply that
it answers.

Claude Code replaces an `additionalContext` over 10,000 characters with a file path and a short
preview, and does not ask the agent to read the file (https://code.claude.com/docs/en/hooks.md).
So the hook keeps its text under `LIMIT`, and the advisor searches the transcript for the rest.

The advisor quotes the token in its reply, which shows that the context arrived. The token is a
hash of the context, so a second run with the same messages gives the same text.

If the transcript gives no message, the hook tells the advisor that it has only the brief. A fault
never blocks the advisor.
"""

import hashlib
import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

# The cap of Claude Code is 10,000. The margin covers a change in how it counts.
LIMIT = 9_000
MESSAGE_LIMIT = 2_000
REPLY_LIMIT = 1_000
CUT = " [cut] "

# Claude Code writes these as user text, but the user did not type them.
NOT_TYPED = ("<local-command", "<command-name>", "<bash-", "<task-notification", "[Request interrupted")

# Claude Code puts the reason that the user types for a rejected tool call or plan after this text.
REJECTION = re.compile(r"The user doesn't want to proceed with this tool use\..*?the user said:\n", re.DOTALL)


@dataclass(frozen=True)
class Exchange:
    """A message of the user, and the end of the reply that it answers."""

    reply: str
    message: str

    def render(self) -> str:
        before = f"Claude, before this message: {self.reply}\n" if self.reply else ""
        return f"{before}User: {self.message}"


@dataclass(frozen=True)
class Turn:
    """The text of one record, from Claude or from the user."""

    uuid: str
    by_claude: bool
    text: str


def size(text: str) -> int:
    """Count UTF-16 units, as JavaScript does, because Claude Code measures the cap."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def clip_middle(text: str, limit: int) -> str:
    """Keep the start and the end, because a long message often ends with its question."""
    if len(text) <= limit:
        return text
    half = (limit - len(CUT)) // 2
    return text[:half] + CUT + text[-half:]


def text_of(content: object) -> str:
    """Return the text of a message. A tool result or an image gives no text."""
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    parts = [
        block["text"] for block in content if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
    ]
    return "\n".join(parts).strip()


def rejection_reason(content: object) -> str:
    """Return the reason that the user typed to reject a tool call, or an empty string."""
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
            text = text_of(block.get("content"))
            if found := REJECTION.match(text):
                return f"[rejected a tool call] {text[found.end() :]}"
    return ""


def from_user(record: dict[str, object]) -> bool:
    """Say whether the user wrote the record. An old record has no origin, so its absence passes."""
    origin = record.get("origin")
    kind = origin.get("kind") if isinstance(origin, dict) else None
    return kind in (None, "human") and not record.get("isMeta") and not record.get("isCompactSummary")


def note_on(result: dict[str, object], question: str) -> str:
    """Return the note that the user added to an answer in a dialog, or an empty string."""
    annotations = result.get("annotations")
    annotation = annotations.get(question) if isinstance(annotations, dict) else None
    note = annotation.get("notes") if isinstance(annotation, dict) else None
    return f" (note: {note})" if note else ""


def user_text(record: dict[str, object]) -> str:
    """Return what the user typed or chose in this record, or an empty string."""
    attachment = record.get("attachment")
    if isinstance(attachment, dict):
        # A message that the user sends while Claude works arrives as an attachment.
        origin = attachment.get("origin")
        typed = attachment.get("type") == "queued_command" and isinstance(origin, dict) and origin.get("kind") == "human"
        return text_of(attachment.get("prompt")) if typed else ""
    message = record.get("message")
    if record.get("type") != "user" or not isinstance(message, dict) or not from_user(record):
        return ""
    result = record.get("toolUseResult")
    if isinstance(result, dict) and isinstance(result.get("answers"), dict):
        return "\n".join(f"{question} -> {answer}{note_on(result, question)}" for question, answer in result["answers"].items())
    if reason := rejection_reason(message.get("content")):
        return reason
    text = text_of(message.get("content"))
    return "" if text.startswith(NOT_TYPED) else text


def records(transcript: Path) -> Iterator[dict[str, object]]:
    """Yield each record of the main conversation. The last line can be incomplete in a live session."""
    with transcript.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and not record.get("isSidechain"):
                yield record


def read_turns(transcript: Path) -> list[Turn]:
    """Return the turns of the conversation, without those that the user rewound.

    After a rewind, the transcript keeps the old message, and the new one gets the same parent. So the
    newest typed message of a parent stays, and an older one goes with all that followed it. The chain
    of parents back from the last record is not a safe test, because Claude Code can break that chain,
    and each message before the break would go.
    """
    turns: list[Turn] = []
    parents: dict[str, str] = {}
    newest: dict[str, str] = {}
    rewound: set[str] = set()
    for record in records(transcript):
        uuid, parent = str(record.get("uuid") or ""), str(record.get("parentUuid") or "")
        parents[uuid] = parent
        message = record.get("message")
        by_claude = record.get("type") == "assistant" and isinstance(message, dict)
        text = text_of(message.get("content")) if by_claude else user_text(record)
        if not text:
            continue
        turns.append(Turn(uuid, by_claude, text))
        # The results of parallel tool calls can share a parent, so only a typed message replaces another.
        if uuid and parent and record.get("type") == "user" and not record.get("toolUseResult"):
            replaced = newest.get(parent, uuid)
            if replaced != uuid:
                rewound.add(replaced)
            newest[parent] = uuid
    # A parent comes before its children in the file, so one pass finds all that followed.
    for uuid, parent in parents.items():
        if parent in rewound:
            rewound.add(uuid)
    return [turn for turn in turns if turn.uuid not in rewound]


def read_exchanges(transcript: Path) -> list[Exchange]:
    """Return each message of the user, oldest first."""
    exchanges: list[Exchange] = []
    reply = ""
    for turn in read_turns(transcript):
        if turn.by_claude:
            reply = turn.text
            continue
        text = turn.text
        end = reply if len(reply) <= REPLY_LIMIT else CUT.lstrip() + reply[-REPLY_LIMIT:]
        exchanges.append(Exchange(end, clip_middle(text, MESSAGE_LIMIT)))
        reply = ""
    return exchanges


def choose(exchanges: list[Exchange], space: int) -> tuple[list[str], int]:
    """Return the first message and the newest ones that fit in *space*, and the count left out.

    The first message states the task, so it stays when the messages after it do not fit.
    """
    first = exchanges[0].render()
    space -= size(first) + 2
    newest: list[str] = []
    for exchange in reversed(exchanges[1:]):
        text = exchange.render()
        if size(text) + 2 > space:
            break
        space -= size(text) + 2
        newest.append(text)
    return [first, *reversed(newest)], len(exchanges) - 1 - len(newest)


def build_context(transcript: Path) -> str:
    """Return the text for the advisor. A transcript with no message raises `ValueError`."""
    exchanges = read_exchanges(transcript)
    if not exchanges:
        raise ValueError(f"{transcript} holds no message of the user")
    head = (
        "Advisor context: the messages of the user in this session, oldest first. "
        f'"{CUT.strip()}" marks text that the hook left out.\n'
        f"Session transcript, to search for the rest: {transcript}\n"
    )
    # The space for the token line and the line about the messages left out.
    messages, left_out = choose(exchanges, LIMIT - size(head) - 200)
    if left_out:
        messages.insert(1, f"[{left_out} messages left out here. Search the transcript for them.]")
    body = "\n\n".join(messages)
    token = hashlib.sha256(body.encode("utf-8", "surrogatepass")).hexdigest()[:8]
    return f"{head}Context token: {token}\n\n{body}"


def main() -> int:
    try:
        context = build_context(Path(json.loads(sys.stdin.read())["transcript_path"]))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"advisor context hook: {error!r}", file=sys.stderr)
        context = (
            "The session context is not available, so you have only the brief of the caller. Start your reply with `Context: brief only`."
        )
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": context}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
