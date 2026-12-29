#!/usr/bin/env python3
"""PostToolUse and SessionStart hook. Adds the accessibility guide once to each agent that works on UI files.

The context from a `PostToolUse` hook reaches only the agent that made the call, so each subagent
gets its own guide. An empty marker file for each agent records that the guide is in its context. A
clear or a compact drops the guide from the context, so the `SessionStart` event deletes the marker.

Bash counts, because a session often reads its first UI file with `cat` or `sed`. A command that
holds only a glob or a URL does not count, because it names no file of the project.

The guide comes with a second text, `guides/project-checks.md`, which asks Claude to suggest an
accessibility linter and an axe scan if the project lacks them. Only the first sessions of a
repository get that text, so a user who does not want a tool does not hear of it forever. The names
of those sessions are in `${CLAUDE_PLUGIN_DATA}/suggested`. If the hook cannot write there, it adds
the guide alone.

On any other fault, the hook prints nothing and exits 0. That includes a marker that it cannot write,
because without a marker it would add the guide on every call. `tools/audit_sessions.py` imports
this module to find UI edits and guide loads, so the audit and the hook agree.
"""

import contextlib
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path, PurePosixPath

GUIDES = Path(__file__).resolve().parent.parent / "guides"
GUIDE = GUIDES / "accessibility-core.md"
CHECKS_GUIDE = GUIDES / "project-checks.md"
GUIDE_HEADER = "The accessibility plugin adds this guide, because you work on a UI file."
SESSIONS_THAT_ASK = 3
SKIPPED_FOLDERS = {"node_modules", "storybook-static", ".astro", ".next", ".nx", "venv", "site-packages"}
# Below a source folder, such a name is a route or a module, as in `src/app/build/page.tsx`.
OUTPUT_FOLDERS = {"dist", "build", "coverage"}
SOURCE_FOLDERS = {"src", "app"}
# A name needs a stem, so the pattern `\.html` in a grep command is not a file.
UI_NAME = re.compile(r"[\w$)\]}-](?:\.(?:tsx|jsx|vue|svelte|astro|css|scss|sass|less)$|\.html?(?:\.|$))", re.IGNORECASE)
SCRIPT_SUFFIXES = (".ts", ".mts", ".js", ".mjs")
# A script is UI code if it holds a Lit template, an Angular component or JSX, changes the
# page through the DOM, moves focus, or changes the page address without a reload. A Lit tag starts an
# expression, because the text `text/html` in backticks also ends in `html` and a backtick. JSX needs a
# closing tag, because a type cast such as `return <Row>value` looks like its start.
UI_CODE = re.compile(
    r"(?:^|[=(\[{,:?&|>]|\b(?:return|yield))[ \t]*(?:html|css)`"
    r"|\.focus\(|\.innerHTML\b|\.replaceChildren\(|\b(?:popstate|hashchange)\b|\bhistory\.(?:pushState|replaceState)\b"
    r"|@Component\(|(?:\breturn|=>)\s*\(?\s*<[A-Za-z>][^;]{0,2000}?(?:/>|</)"
    r"|\bdocument\.(?:title|body|activeElement|addEventListener|createElement|getElementById|querySelector(?:All)?)\b",
    re.MULTILINE,
)
QUOTED = re.compile(r"\"([^\"]*)\"|'([^']*)'")
CHANGED_FOLDER = re.compile(r"\bcd\s+[\"']?([^\s\"';&|]+)")
WORD = re.compile(r"[^\s\"'`|&;<>()]+")
MARKER_AGE = 30 * 86_400


def in_skipped_folder(path: str, cwd: str) -> bool:
    """Answer whether *path* is in a dependency or build folder. Folders above *cwd* do not count, because a project can live in `build`."""
    pure = PurePosixPath(path)
    if cwd and pure.is_relative_to(cwd):
        pure = pure.relative_to(cwd)
    folders = pure.parts[:-1]
    source = next((index for index, name in enumerate(folders) if name in SOURCE_FOLDERS), len(folders))
    return not SKIPPED_FOLDERS.isdisjoint(folders) or not OUTPUT_FOLDERS.isdisjoint(folders[:source])


def is_ui_path(path: str, cwd: str = "") -> bool:
    """Answer whether the name of *path* is a UI file outside each dependency and build folder."""
    return UI_NAME.search(PurePosixPath(path).name) is not None and not in_skipped_folder(path, cwd)


def holds_ui_code(text: str) -> bool:
    """Answer whether *text* of a script builds or changes a page. `UI_CODE` lists the signs."""
    return UI_CODE.search(text) is not None


def names_in_command(command: str) -> list[str]:
    """Return each word of *command* that can be a file, and each quoted string whole.

    A name such as `report (2).html` is more than one word.
    """
    names = [*WORD.findall(command), *(double or single for double, single in QUOTED.findall(command))]
    return [name for name in names if "://" not in name and not set("*?").intersection(name)]


def expanded(path: str) -> str:
    """Replace `~` and each variable that the hook has too, such as `$HOME`."""
    return os.path.expanduser(os.path.expandvars(path))


def is_ui_file(path: str, cwd: str, folders: list[str]) -> bool:
    """Answer whether *path* is a UI file. The name decides, except for a script, whose text decides.

    A relative script can be in *cwd*, or in one of *folders* that the command changes to.
    """
    if not path.endswith(SCRIPT_SUFFIXES):
        return is_ui_path(path, cwd)
    if in_skipped_folder(path, cwd):
        return False
    for folder in dict.fromkeys([cwd, *folders]):
        script = Path(cwd, folder, expanded(path))
        with contextlib.suppress(OSError):
            # A read of a named pipe would wait forever, so read only a regular file.
            if script.is_file():
                return holds_ui_code(script.read_text(encoding="utf-8", errors="replace"))
    return False


def touches_ui_file(tool_name: str, tool_input: dict[str, object], cwd: str = "") -> bool:
    """Answer whether one tool call reads, writes or names a UI file."""
    value = tool_input.get("command" if tool_name == "Bash" else "file_path")
    if not isinstance(value, str):
        return False
    if tool_name != "Bash":
        return is_ui_file(value, cwd, [])
    folders = [expanded(folder) for folder in CHANGED_FOLDER.findall(value)]
    return any(is_ui_file(name, cwd, folders) for name in names_in_command(value))


def marker_name(session: str, agent: str) -> str:
    """Join both IDs with a period, which neither can hold, so one session never matches the prefix of another."""
    return ".".join(re.sub(r"[^A-Za-z0-9_-]", "", part) for part in (session, agent))


def repository(cwd: str) -> str:
    """Name the repository that holds *cwd* by its `.git` folder, which all of its worktrees share. Outside git, return *cwd*."""
    for folder in (Path(cwd), *Path(cwd).parents):
        git = folder / ".git"
        if git.is_file():
            state = folder / git.read_text(encoding="utf-8").strip().removeprefix("gitdir: ")
            common = state / "commondir"
            return str((state / common.read_text(encoding="utf-8").strip() if common.is_file() else state).resolve())
        if git.is_dir():
            return str(git.resolve())
    return cwd


def checks_text(data: Path, cwd: str, session: str) -> str:
    """Return the text on the checks of the project. It is empty if other sessions of the repository used up the count."""
    try:
        text = CHECKS_GUIDE.read_text(encoding="utf-8")
        sessions = data / "suggested" / hashlib.sha256(repository(cwd).encode()).hexdigest()[:20]
        mine = sessions / marker_name(session, "")
        if not mine.exists():
            sessions.mkdir(parents=True, exist_ok=True)
            if len(list(sessions.iterdir())) >= SESSIONS_THAT_ASK:
                return ""
            mine.touch()
    except OSError, ValueError:
        return ""
    return text


def add_guide(event: dict[str, object], loaded: Path, session: str, agent: str) -> None:
    """Print the guide if this agent works on a UI file and has no marker."""
    tool_name, tool_input = event.get("tool_name"), event.get("tool_input")
    if not isinstance(tool_name, str) or not isinstance(tool_input, dict):
        return
    cwd = event.get("cwd")
    cwd = cwd if isinstance(cwd, str) else ""
    marker = loaded / marker_name(session, agent)
    if marker.exists() or not touches_ui_file(tool_name, tool_input, cwd):
        return
    # Read the guide first, so a missing guide leaves no marker.
    guide = GUIDE.read_text(encoding="utf-8")
    loaded.mkdir(parents=True, exist_ok=True)
    # Exclusive mode fails if the marker exists, so one of two calls at the same time adds the guide.
    marker.open("x").close()
    context = "\n".join([f"{GUIDE_HEADER} The file {GUIDE} holds the guide.\n", guide, checks_text(loaded.parent, cwd, session)])
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}))


def reset(loaded: Path, session: str, agent: str) -> None:
    """Delete the marker of *agent*, or every marker of the session if there is no agent, and each old marker."""
    # Inferred, not tested: after a subagent compacts, the event holds its `agent_id`. Without that ID, this
    # deletes every marker of the session, and the only cost is a second load of the guide.
    name = marker_name(session, agent)
    oldest = time.time() - MARKER_AGE
    for marker in loaded.iterdir():
        same = marker.name == name if agent else marker.name.startswith(name)
        # Another session can delete an old marker first, and that must not stop the loop.
        with contextlib.suppress(FileNotFoundError):
            if same or marker.stat().st_mtime < oldest:
                marker.unlink()


def main() -> None:
    event = json.load(sys.stdin)
    session, agent = event.get("session_id"), event.get("agent_id") or ""
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not data or not isinstance(session, str) or not session or not isinstance(agent, str):
        return
    loaded = Path(data) / "loaded"
    if event.get("hook_event_name") == "SessionStart":
        reset(loaded, session, agent)
    else:
        add_guide(event, loaded, session, agent)


if __name__ == "__main__":
    # An input that is not a JSON object fails in `main`, and it must not stop the session either.
    try:
        main()
    except OSError, ValueError, AttributeError, RecursionError:
        sys.exit(0)
