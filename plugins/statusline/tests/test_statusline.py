#!/usr/bin/env python3
"""Regression harness for statusline-command.sh."""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "statusline-command.sh"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x1b\([A-Z]")
TERM = os.environ.get("TERM") or "xterm-256color"
GIT_ENV = dict(
    os.environ,
    GIT_AUTHOR_NAME="t",
    GIT_AUTHOR_EMAIL="t@example.com",
    GIT_COMMITTER_NAME="t",
    GIT_COMMITTER_EMAIL="t@example.com",
    GIT_CONFIG_GLOBAL="/dev/null",
    GIT_CONFIG_SYSTEM="/dev/null",
)


def tput(*args: str) -> str:
    """Return the terminal code that the script gets from the same tput call."""
    return subprocess.run(
        ["tput", *args],
        capture_output=True,
        text=True,
        check=True,
        env=dict(os.environ, TERM=TERM),
    ).stdout


BOLD = tput("bold")
RED = tput("setaf", "1")
GREEN = tput("setaf", "2")
PURPLE = tput("setaf", "5")
BLUE = tput("setaf", "4")
RESET = tput("sgr0")


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=GIT_ENV,
    ).stdout.strip()


def make_repo(path: Path) -> Path:
    """Create a repo on `main` with one committed file."""
    path.mkdir(parents=True)
    git(path, "init", "-q", "-b", "main")
    (path / "f.txt").write_text("one\n")
    git(path, "add", "f.txt")
    git(path, "commit", "-q", "-m", "first")
    return path


def render_raw(
    repo: Path,
    home: str | None = None,
    context_window: dict[str, object] | None = None,
) -> str:
    """Run the script and return stdout with ANSI codes intact."""
    if context_window is None:
        context_window = {
            "used_percentage": 42,
            "total_input_tokens": 1500,
            "total_output_tokens": 500,
        }
    payload = {
        "model": {"display_name": "Opus"},
        "workspace": {"current_dir": str(repo)},
        "context_window": context_window,
    }
    env = dict(os.environ, TERM=TERM)
    if home is not None:
        env["HOME"] = home
    proc = subprocess.run(
        ["bash", str(SCRIPT)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        return "EXIT " + str(proc.returncode) + ": " + proc.stderr.strip()
    return proc.stdout


def strip(raw: str) -> str:
    return ANSI.sub("", raw)


def pct(value: object, tokens_in: int = 0, tokens_out: int = 0) -> dict[str, object]:
    return {
        "used_percentage": value,
        "total_input_tokens": tokens_in,
        "total_output_tokens": tokens_out,
    }


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        deep = root / "a" / "b" / "c" / "d"
        deep.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(deep)], check=True)
        got = strip(render_raw(deep))
        inside = strip(render_raw(deep, home=tmp))
        outside = strip(render_raw(deep, home="/nonexistent-home"))

        clean = make_repo(root / "clean")
        clean_raw = render_raw(clean)

        dirty = make_repo(root / "dirty")
        (dirty / "f.txt").write_text("two\n")
        dirty_raw = render_raw(dirty)

        staged = make_repo(root / "staged")
        (staged / "g.txt").write_text("new\n")
        git(staged, "add", "g.txt")
        staged_raw = render_raw(staged)

        stashed = make_repo(root / "stashed")
        (stashed / "f.txt").write_text("two\n")
        git(stashed, "stash", "-q")
        stashed_raw = render_raw(stashed)

        detached = make_repo(root / "detached")
        sha = git(detached, "rev-parse", "--short", "HEAD")
        git(detached, "checkout", "-q", "--detach")
        detached_raw = render_raw(detached)

        plain = root / "plain"
        plain.mkdir()
        plain_raw = render_raw(plain)

        def ctx(value: object, tin: int = 0, tout: int = 0) -> str:
            return render_raw(clean, context_window=pct(value, tin, tout))

        ctx_74 = ctx(74)
        ctx_75 = ctx(75)
        ctx_float = ctx("74.9")
        ctx_float_high = ctx("75.5")
        ctx_none = render_raw(clean, context_window={"total_input_tokens": 1, "total_output_tokens": 1})
        tok_999 = ctx(10, 600, 399)
        tok_1000 = ctx(10, 600, 400)
        tok_zero = render_raw(clean, context_window={"used_percentage": 10})

    red_ctx = f" {BOLD}{RED}[ctx:"
    checks = [
        ("model", "Opus" in got),
        ("branch", "(main" in got),
        ("context", "[ctx:42%]" in got),
        ("tokens", "[tok:2.0k]" in got),
        ("folder under home", inside.startswith("~/…/c/d")),
        ("folder outside home", outside.startswith("/…/c/d")),
        ("clean repo has no markers", "(main)" in strip(clean_raw)),
        ("clean branch is purple", f"({PURPLE}main{RESET})" in clean_raw),
        ("not a repo has no git info", "(" not in strip(plain_raw).split("Opus")[0]),
        ("dirty marker is red *", f"{RED}*{RESET}" in dirty_raw),
        ("dirty text", "(main *)" in strip(dirty_raw)),
        ("dirty has no staged marker", "+" not in strip(dirty_raw)),
        ("staged marker is green +", f"{GREEN}+{RESET}" in staged_raw),
        ("staged text", "(main +)" in strip(staged_raw)),
        ("staged has no dirty marker", "*" not in strip(staged_raw)),
        ("stash marker is blue $", f"{BLUE}${RESET}" in stashed_raw),
        ("stash text", "(main $)" in strip(stashed_raw)),
        ("clean has no stash marker", "$" not in strip(clean_raw)),
        ("detached branch is red sha", f"({RED}{sha}...{RESET})" in detached_raw),
        ("detached is not purple", PURPLE not in detached_raw),
        ("ctx 74 is plain", "[ctx:74%]" in ctx_74 and red_ctx not in ctx_74),
        ("ctx 75 is bold red", f"{red_ctx}75%]{RESET}" in ctx_75),
        ("ctx 74.9 is plain", "[ctx:74.9%]" in ctx_float and red_ctx not in ctx_float),
        ("ctx 75.5 is bold red", f"{red_ctx}75.5%]{RESET}" in ctx_float_high),
        ("ctx absent hides indicator", "[ctx:" not in ctx_none),
        ("tokens 999 stay whole", "[tok:999]" in tok_999),
        ("tokens 1000 get k", "[tok:1.0k]" in tok_1000),
        ("tokens absent are 0", "[tok:0]" in tok_zero),
    ]
    failures = 0
    for name, ok in checks:
        if not ok:
            failures += 1
        print(f"{'ok ' if ok else 'FAIL'} {name}")
    if failures:
        print(repr(got))
    print("FAILURES:" if failures else "ALL PASS", failures or "")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
