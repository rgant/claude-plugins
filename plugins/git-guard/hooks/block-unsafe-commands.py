#!/usr/bin/env python3
"""PreToolUse hook for the Bash tool. Block a command that can lose the user's work or hide type errors.

The hook reads the tool input as JSON on stdin. It exits 2 to block a git command that can discard
work, change the index, make or publish a commit, or destroy a recovery path. It also blocks
`--writebaseline`, an option of a type checker.

This is a denylist: a command that `DENY` does not match is permitted. Read-only git commands pass
because no pattern names them.

`git worktree` is not blocked on purpose, except `add -B`, which can move an existing branch. A
worktree is an isolated checkout, so add, remove, move, and prune touch nothing in the main working
tree. `remove --force` is necessary in practice, because
an installed node_modules leaves a worktree permanently dirty from the point of view of git.

`git remote` is not blocked, because no local work depends on it.

`git apply` without an index option is also not blocked. It writes only working-tree files, as an
editor does.

`hooks.json` turns each failure of this script into exit 2, because Claude Code runs the command
after any other error code, and the guard would be off with no sign. Tests:
tests/test_block_unsafe_commands.py.
"""

import json
import os
import re
import signal
import sys
from pathlib import Path

TIME_LIMIT = 5  # seconds

BASELINE_MESSAGE = """\
BLOCKED: --writebaseline mass-suppresses type errors and bakes them into the
baseline file. Fix the underlying type errors instead, or ask the user to run
the baseline regeneration themselves if it is intentional."""

GIT_MESSAGE = """\
BLOCKED: that git subcommand mutates git state (index, working tree, HEAD, or
config) or destroys recovery paths. The user signs their commits and curates the
index manually, so Claude must stay out of git state changes. Use read-only git
commands (diff, log, status, show, blame, ls-files, rev-parse, reflog show) or
ask the user to run the change themselves.

If you want this command to undo a mistake, stop and tell the user first. An
undo such as `git checkout` also discards unrelated work in the same files.
Do not reach the same undo another way, such as an edit by hand or
`git show HEAD:<file> > <file>`. One exception: if you broke a file on purpose
to test it, and you copied it first, restore it from that copy.

If you genuinely need this command for the current task, stop and tell the user
why, then let them run it.

If you believe this command does NOT alter git state and should be permitted,
say so and ask the user to update this script. Do not work around it. The
pattern is broad on purpose and matches some read-only commands by accident
(for example a branch with the same name as a blocked verb)."""

BASELINE = re.compile(r"(?<![\w-])--writebaseline(?![\w-])")

# Each of these programs can run text that it gets as an argument or on stdin. `xargs` cannot run its
# input if it starts a program that only reads or prints.
RUNNER = (
    r"(?<![\w.-])(?:bash|dash|ksh|sh|zsh|eval|source|alias|trap|ssh|su|sudo|watch|parallel|tmux"
    r"|xargs(?!(?:[^\S\n]+-(?:[0oprtx]+|[EIJLPRSadns][^\S\n]*[^\s|;&]+))*"
    r"[^\S\n]+(?:basename|cat|dirname|du|echo|file|grep|head|ls|rg|stat|tail|wc)\b)"
    r")(?![\w-])"
)
# awk can run text too, unless its program is one quoted literal with no `system`, `getline`, or `|`.
# A program from a file, a variable, or a heredoc is not visible here, so it counts as a runner.
AWK_RUNNER = (
    r"(?<![\w.-])[gmn]?awk(?![\w-])"
    r"(?!(?:[^\S\n]+-[Fv][^\S\n]*(?:'[^']*'|\"[^\"]*\"|[^\s'\"|;&])+)*[^\S\n]+'(?:(?!system|getline)[^'|]|\|\|)*+')"
)
RUNS_STDIN = re.compile(rf"{RUNNER}|{AWK_RUNNER}")
AWK = re.compile(AWK_RUNNER)
RUNS_ARGUMENT = re.compile(
    RUNNER + r"|\benv\s+-\w*S"
    r"|\bsubmodule\b[^\n;|&]*\sforeach\b"
    r"|\b(?:python[\d.]*|perl|ruby|node|php|osascript)\b[^\n;|&]*\s(?:-\w*[ceErp](?!\w)|--(?:eval|print|run)\b)"
)
QUOTED_HEREDOC = re.compile(r"(?ms)^([^\n]*<<-?\s*([\"'])(\w+)\2[^\n]*)\n.*?^(\t*\3)[ \t]*$")
UNSCANNABLE = re.compile(r"(?<!<)<<(?!<)-?\s*[\w\\$]|\besac\b")
ASSIGNMENT = re.compile(r"(?:^|[\s;&|(])\w+=$")
# A variable or an array that holds a git command, and a use of a variable.
GIT_VARIABLE = re.compile(
    r"(?:^|[\s;&|(])(\w+)=(?:([\"'])(?:[^\s\"']*/)?(git(?:\s(?:(?!\2)[^\n])*)?)\2"
    r"|\(\s*(?:[^\s()]*/)?(git(?:\s[^)\n]*)?)\)"
    r"|(?:[^\s;|&()\"']*/)?(git)(?=[\s;|&)]|$))"
)
VARIABLE_USE = re.compile(r"\"?\$(?:\{(\w+)(?:\[[@*]\])?\}|(\w+))\"?")
ONE_WORD_QUOTE = re.compile(r"\$?([\"'])([\w./:=@+-]+)\1")
# Text can reach a runner in another pipeline through a variable or a file that this pipeline writes.
CARRIES_TEXT = re.compile(r"(?:^|[\s;&|(])\w+(?:\[[^\]]*\])?\+?=|>(?!&\d|\s*/dev/null\b)|\b(?:printf|sed|tee)\b")
# These forms pass text between pipelines, so the hook cannot judge each pipeline alone.
SHARES_TEXT = re.compile(
    r"(?<![\w./-])(?:coproc|exec|for|function|if|mapfile|read|readarray|select|set|until|while)(?![\w./=-])"
    r"|\(\s*\)|(?:^|[\s;&|(])\{\s"
)

# A gap or an argument stays on one line, and an argument stops at a shell operator.
GAP = r"[^\S\n]+"
ARG = r"[^\s|;&]+"
ARGS = rf"(?:{GAP}{ARG})*"
# These arguments also stop at a command substitution, because the `-C` in `git branch --contains
# $(git -C <path> ...)` belongs to the inner git.
OWN_ARGS = rf"(?:{GAP}[^\s|;&()`]+)*"
GIT = r"(?<![\w./-])git"
# Global options such as `-C <path>` can sit between `git` and the verb.
GLOBAL_OPTIONS = rf"(?:{GAP}(?:-[cC]{GAP}{ARG}|--no-pager|-P|--no-optional-locks))*"

CONFIG_SCOPE = rf"(?:--(?:global|local|system|worktree|show-origin|show-scope|null|bool|int|bool-or-int|path)|-z|--type(?:=|{GAP}){ARG})"
# A verb name after one of these read-only verbs is a path, a ref, or a search word.
READ_ONLY = (
    r"blame|cat-file|describe|diff|diff-tree|for-each-ref|grep|log|ls-files|ls-tree|merge-base|rev-list|rev-parse"
    r"|shortlog|show|show-ref|status"
)
PLAIN_WORD = re.compile(r"(?!git$)\w[\w-]*")
QUOTED_VERB = re.compile(
    rf"({GIT}{GLOBAL_OPTIONS}(?:{GAP}(?:config|reflog|replace|sparse-checkout|stash|submodule|worktree))?{GAP})\$?([\"'])([\w-]+)\2"
)
PERMITTED = re.compile(
    rf"({GIT}){GLOBAL_OPTIONS}{GAP}("
    rf"worktree(?!{GAP}add{OWN_ARGS}{GAP}-[a-zA-Z]*B)|remote|help|{READ_ONLY}"
    rf"|stash{GAP}(?:list|show)"
    rf"|config(?:{GAP}{CONFIG_SCOPE})*{GAP}(?:--(?:get|get-all|get-regexp|list)|-l|get|list)"
    r")(?=[\s;|&)`]|$)"
)
# A key with no value after it is a read. `xargs` and `parallel` add arguments that the text does not show.
CONFIG_READ = re.compile(
    rf"({GIT}){GLOBAL_OPTIONS}{GAP}(config(?:{GAP}{CONFIG_SCOPE})*{GAP}[\w-]+\.[\w./:@-]+)"
    rf"(?=(?:{GAP}\d*>(?:&\d|[^\S\n]*[^\s|;&()`]+))*\s*(?:[;|)`]|&(?!>)|\n|$))"
)
ADDS_ARGUMENTS = re.compile(r"\b(?:xargs|parallel)\b")
APPLY = re.compile(rf"({GIT}){GLOBAL_OPTIONS}{GAP}(apply)(?=\s|$)({ARGS})")
APPLY_INDEX = re.compile(r"\s(?:--index|--cached|--3way|-3|--intent-to-add|-N)(?=[\s=]|$)")
APPLY_REPORT = re.compile(r"\s--(?:check|stat|numstat|summary)(?=\s|$)")
APPLY_FORCED = re.compile(r"\s--apply(?=\s|$)")

TEMP_ROOTS = ("/tmp/", "/private/tmp/", "/var/folders/", "/private/var/folders/")
VALUE_OPTION = r"(?:-c|--(?:attr-source|config-env|git-dir|namespace|work-tree))"
# An environment or flag override can point the command back at a real repository. A push leaves the
# machine. Either one voids the scratch exemption for the whole command.
OVERRIDE = re.compile(r"GIT_DIR|GIT_WORK_TREE|GIT_INDEX_FILE|GIT_COMMON_DIR|--git-dir|--work-tree|\bpush\b")
# Git uses the last `-C` before the verb, so a second one there voids the exemption. A `-C` after the
# verb is an option of that verb.
SCRATCH = re.compile(
    rf"({GIT})((?:{GAP}-c{GAP}{ARG})*{GAP}-C{GAP})(\"?[^\s\"]+\"?)(?=\s|$)(?!(?:{GAP}(?:{VALUE_OPTION}{GAP}{ARG}|-{ARG}))*{GAP}-C\b)"
)

# The verbs that change the index, the working tree, a ref, or the config, and the verbs that destroy
# unreachable objects or reflog entries, which are the recovery paths after a mistake.
DENIED_FORMS = (
    r"add|am|apply|bisect|checkout-index|cherry-pick|clean|commit|config|filter-branch|filter-repo|gc|maintenance|merge|mv"
    r"|prune|pull|push|read-tree|rebase|repack|reset|restore|revert|rm|stash|switch|checkout|update-index|update-ref",
    rf"branch{OWN_ARGS}{GAP}(?:-[a-zA-Z]*[dDmMcCf][a-zA-Z]*|--(?:delete|move|copy|force|edit-description))",
    rf"reflog{GAP}(?:expire|delete)",
    rf"replace{GAP}(?!-l|--list|--format){ARG}",
    rf"sparse-checkout{GAP}(?:add|disable|init|reapply|set)",
    rf"submodule{GAP}(?:add|deinit|update)",
    rf"symbolic-ref{ARGS}{GAP}(?:-d|--delete|[^\s|;&-][^\s|;&]*{GAP}refs/{ARG})",
    rf"worktree{GAP}add{OWN_ARGS}{GAP}-[a-zA-Z]*B[^\s|;&]*",
    rf"tag{OWN_ARGS}{GAP}(?:-[a-zA-Z]*[df][a-zA-Z]*|--(?:delete|force))",
    # A refspec with a destination moves a ref of this repository. A tracking ref is not local work. A
    # refspec comes after the repository argument, and a URL is not a refspec.
    rf"fetch(?:{GAP}-{ARG})*{GAP}[^\s|;&-][^\s|;&]*{ARGS}{GAP}[\"']?\+?[^\s|;&:@\"'+-][^\s|;&:@]*:(?!//|refs/remotes/){ARG}",
)
DENY = re.compile(rf"{GIT}{ARGS}{GAP}(?:{'|'.join(DENIED_FORMS)})(?![\w/-]|\.\w)")


def drop_heredoc(match: re.Match[str]) -> str:
    return match.group(0) if RUNS_STDIN.search(match.group(1)) else f"{match.group(1)}\n{match.group(4)}"


def drop_data(text: str) -> list[tuple[str, str]]:
    """Return each pipeline of *text*, whole and then without its comments and quoted data.

    Raise IndexError if a quote never ends.

    Quoted text with a space in it, such as a title or a message, is data. A command inside `$(...)` or
    backticks runs even within double quotes, so it stays. A git command in a variable stays too,
    because `$NAME` can run it.
    """
    pipelines: list[tuple[str, str]] = []

    def is_data(start: int, content: str) -> bool:
        assigned = ASSIGNMENT.search(text[max(0, start - 200) : start])
        return bool(re.search(r"\s", content)) and not (assigned and re.match(r"\s*(?:\S*/)?git\s", content))

    def separator(i: int, last: str) -> int:
        """Return the length of the operator at *i* that ends a pipeline, or 0."""
        if text.startswith(("&&", "||"), i):
            return 2
        if text[i] == "&":
            return 0 if text[i - 1 : i] in {">", "<", "|"} or text.startswith("&>", i) else 1
        return int(text[i] == ";" or (text[i] == "\n" and last != "|"))

    def scan_command(i: int, closer: str) -> tuple[str, int]:
        out: list[str] = []
        start = i
        last = ""  # The last character that is not a space. A newline after `|` does not end a pipeline.
        while i < len(text):
            char = text[i]
            if not closer and (width := separator(i, last)):
                out.append(text[i : i + width])
                i += width
                pipelines.append((text[start:i], "".join(out)))
                out, start, last = [], i, ""
                continue
            if char != "#" and not char.isspace():
                last = char
            if char == closer:
                return "".join(out), i + 1
            if char == "\\":
                out.append(text[i : i + 2])
                i += 2
            elif char == "'":
                escapes = text[i - 1 : i] == "$"
                end = i + 1
                while text[end] != "'":
                    end += 2 if escapes and text[end] == "\\" else 1
                quoted = text[i : end + 1]
                out.append('""' if is_data(i, quoted[1:-1]) else quoted)
                i = end + 1
            elif char == '"':
                quoted, i = scan_double(i + 1)
                out.append(quoted)
            elif char in "(`":
                close = ")" if char == "(" else char
                inner, i = scan_command(i + 1, close)
                out.append(char + inner + close)
            elif char == "#" and (i == 0 or text[i - 1] in " \t\n;&|("):
                while i < len(text) and text[i] != "\n":
                    i += 1
            else:
                out.append(char)
                i += 1
        if closer:
            raise IndexError(f"unclosed {closer}")
        if not closer:
            pipelines.append((text[start:], "".join(out)))
        return "".join(out), i

    def scan_double(i: int) -> tuple[str, int]:
        start = i
        commands: list[str] = []
        while text[i] != '"':
            if text[i] == "\\":
                i += 2
            elif text[i] == "`" or text.startswith("$(", i):
                close = "`" if text[i] == "`" else ")"
                inner, i = scan_command(i + (1 if close == "`" else 2), close)
                commands.append(f"$({inner})")
            else:
                i += 1
        quoted = text[start:i]
        if not is_data(start - 1, quoted):
            return f'"{quoted}"', i + 1
        return '""' + "".join(commands), i + 1

    scan_command(0, "")
    return pipelines


def runnable(pipelines: list[tuple[str, str]], text: str, alone: bool) -> str:
    """Return *text* without the quoted data that no program in it can run.

    A runner such as `bash` can run the quoted text of its own pipeline, and text that another pipeline
    hands to it. If *alone* is false, a runner can reach the text of every pipeline.
    """
    scanned = "".join(scan for _, scan in pipelines)
    # The scan drops an awk program as data, so only the whole pipeline shows what awk can run.
    runs = [bool(RUNS_ARGUMENT.search(scan) or ("awk" in scan and AWK.search(whole))) for whole, scan in pipelines]
    if not any(runs):
        return scanned
    if not alone or "$_" in text or SHARES_TEXT.search(scanned):
        return text
    return "".join(
        whole if run or "awk" in scan or CARRIES_TEXT.search(scan) else scan for run, (whole, scan) in zip(runs, pipelines, strict=True)
    )


def expand_git_variables(text: str) -> str:
    """Replace each use of a variable that holds a git command with that command, so `DENY` can see the verb."""
    values: dict[str, str] = {}
    for match in GIT_VARIABLE.finditer(text):
        name = match.group(1)
        # Two values can name two repositories. A bare `git` keeps the scratch exemption of one from the other.
        values[name] = "git" if name in values else match.group(3) or match.group(4) or match.group(5)
    if not values:
        return text
    return VARIABLE_USE.sub(lambda use: values.get(use.group(1) or use.group(2), use.group(0)), text)


def executable_text(command: str) -> str:
    """Return the part of *command* that a shell can run, with one command on each line.

    The quoted text stays when a program can run it, or when the scan cannot tell where a quote ends.
    """
    # A heredoc that a runner reads is a script, so its lines are not pipelines of this command.
    alone = not any(RUNS_STDIN.search(match.group(1)) for match in QUOTED_HEREDOC.finditer(command))
    text = QUOTED_HEREDOC.sub(drop_heredoc, command)
    if not UNSCANNABLE.search(text):
        try:
            text = runnable(drop_data(text), text, alone)
        except IndexError, RecursionError:
            pass  # The whole text stays, so the hook can only block more.
    # Join continued lines only after the scan, because a backslash does not continue a comment.
    text = text.replace("\\\n", "")
    text = re.sub(r"(?<![\w./~-])[^\s;|&()<>\"'`]*/bin/git(?=\s)", "git", text)
    text = expand_git_variables(text)
    # A shell removes the quotes of a word, so `git "reset"` runs `git reset`. A quoted plain word
    # elsewhere, as in `git tag -l "merge"`, is an argument, so it keeps its quotes.
    text = ONE_WORD_QUOTE.sub(lambda word: word.group(0) if PLAIN_WORD.fullmatch(word.group(2)) else word.group(2), text)
    return QUOTED_VERB.sub(r"\1\3", QUOTED_VERB.sub(r"\1\3", text))


def is_scratch(path: str, command: str) -> bool:
    """Tell whether *path* is in a repository of its own under a temp folder, which holds no user work.

    A linked worktree shares its branches, stash, reflog, and config with the main repository, and its
    `.git` is a file. A path with no repository yet can become a worktree in the same command.
    """
    real = os.path.realpath(path)
    if ".." in path or not path.startswith(TEMP_ROOTS) or not f"{real}/".startswith(TEMP_ROOTS):
        return False
    for folder in (Path(real), *Path(real).parents):
        git = folder / ".git"
        if git.is_symlink() or git.exists():
            return git.is_dir() and not git.is_symlink()
    return "worktree" not in command


def hide_permitted(text: str) -> str:
    """Rewrite each permitted `git <form>` in *text* to `git-<form>`, so `DENY` cannot see it.

    `DENY` allows any argument between `git` and the verb, so it would match the `add` of `git worktree
    add`. A rewrite keeps the rest of a chained command in scope: `git worktree add wt && git commit`
    still blocks.
    """
    text = PERMITTED.sub(r"\1-\2", text)
    return text if ADDS_ARGUMENTS.search(text) else CONFIG_READ.sub(r"\1-\2", text)


def deniable_text(command: str) -> str:
    """Return the executable text of *command* with each permitted git command rewritten, so only a denied one can match."""

    def rewrite_apply(match: re.Match[str]) -> str:
        options = match.group(3)
        report_only = APPLY_REPORT.search(options) and not APPLY_FORCED.search(options)
        if APPLY_INDEX.search(options) and not report_only:
            return match.group(0)
        return f"{match.group(1)}-apply{options}"

    def rewrite_scratch(match: re.Match[str]) -> str:
        if is_scratch(match.group(3).strip('"'), command):
            return f"{match.group(1)}-tmp{match.group(2)}{match.group(3)}"
        return match.group(0)

    text = hide_permitted(executable_text(command))
    text = APPLY.sub(rewrite_apply, text)
    if not OVERRIDE.search(command):
        text = SCRATCH.sub(rewrite_scratch, text)
    return text


def changes_git_state(command: str) -> bool:
    return bool(DENY.search(deniable_text(command)))


def main() -> None:
    # A match can be slow on a long line that repeats a git verb. Claude Code runs the command after the
    # hook timeout in `hooks.json`, so the alarm ends this process first, and `hooks.json` then blocks.
    signal.alarm(TIME_LIMIT)
    command = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    if BASELINE.search(command):
        print(BASELINE_MESSAGE, file=sys.stderr)
        sys.exit(2)
    if changes_git_state(command):
        print(GIT_MESSAGE, file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
