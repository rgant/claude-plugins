#!/usr/bin/env python3
"""Run the Stop hook in a scratch repo, and check which files it gives to dprint.

A fake `dprint` records the paths that it gets, so the test runs in CI jobs with no dprint. The hook
must name each uncommitted file, a staged one and an untracked one included. It must leave out a
committed file, a deleted file, and a file that holds a conflict marker.

Run: uv run --no-project --python ">=3.14" tests/test_format_on_stop.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = Path(".claude") / "hooks" / "format-on-stop.sh"


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def git(repo: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *args], cwd=repo, check=True, capture_output=True)


def main() -> None:
    settings = json.loads((REPO / ".claude" / "settings.json").read_text(encoding="utf-8"))
    commands = [hook["command"] for group in settings["hooks"]["Stop"] for hook in group["hooks"]]
    check(len(commands) == 1, f"Stop commands: {commands}")

    with tempfile.TemporaryDirectory() as tmp:
        repo, tools, elsewhere = Path(tmp) / "my repo", Path(tmp) / "bin", Path(tmp) / "elsewhere"
        for folder in (repo / HOOK.parent, tools, elsewhere):
            folder.mkdir(parents=True)
        shutil.copy2(REPO / HOOK, repo / HOOK)
        for name in ("committed.md", "edited.md", "staged.md", "deleted.md", "conflict.md"):
            (repo / name).write_text("One.\n", encoding="utf-8")
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-qm", "base")

        seen = Path(tmp) / "seen.txt"
        fake = tools / "dprint"
        fake.write_text(f'#!/bin/sh\necho "$*" >"{seen}"\ncat >>"{seen}"\n', encoding="utf-8")
        fake.chmod(0o755)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(repo), PATH=f"{tools}:{os.environ['PATH']}")

        def run(path: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                ["/bin/sh", "-c", commands[0]], cwd=elsewhere, env=dict(env, PATH=path), capture_output=True, text=True, check=False
            )

        done = run(env["PATH"])
        check(done.returncode == 0, f"a clean repo: exit {done.returncode}, {done.stderr}")
        check(seen.read_text(encoding="utf-8") == "fmt --stdin-files --allow-no-files\n", "a clean repo gives dprint a file")

        (repo / "edited.md").write_text("Two.\n", encoding="utf-8")
        (repo / "staged.md").write_text("Two.\n", encoding="utf-8")
        git(repo, "add", "staged.md")
        (repo / "deleted.md").unlink()
        (repo / "conflict.md").write_text("<<<<<<< ours\nTwo.\n=======\nThree.\n>>>>>>> theirs\n", encoding="utf-8")
        (repo / "new caf\u00e9.md").write_text("Heading\n=======\n", encoding="utf-8")
        done = run(env["PATH"])
        check(done.returncode == 0, f"a dirty repo: exit {done.returncode}, {done.stderr}")
        files = seen.read_text(encoding="utf-8").splitlines()[1:]
        check(files == ["edited.md", "new caf\u00e9.md", "staged.md"], f"dprint gets {files}")

        # A PATH with only the tools that the hook needs before the check.
        bare = Path(tmp) / "bare"
        bare.mkdir()
        done = run(str(bare))
        check(done.returncode == 1 and done.stderr.startswith("format-on-stop: dprint is not on PATH"), f"no dprint: {done}")
    print("ALL PASS")


if __name__ == "__main__":
    main()
