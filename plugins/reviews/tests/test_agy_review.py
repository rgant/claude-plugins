#!/usr/bin/env python3
"""Regression harness for agy-review.sh, with a fake agy on PATH.

The fake agy saves what it sees in its workspace and its environment, and it prints a result that
the case sets. So the test checks what the script gives the reviewer and how it reads the reply,
with no model call.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "gemini-review" / "scripts" / "agy-review.sh"

# The Google key variables that the script must remove before it runs agy.
GOOGLE_KEYS = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_QUOTA_PROJECT",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_MAPS_API_KEY",
)

FAKE_AGY = """#!/usr/bin/env bash
cp AGENTS.md "$FAKE_OUT/agents.md" 2>/dev/null || : >"$FAKE_OUT/agents.md"
cp REVIEW-GUIDE.md "$FAKE_OUT/guide.md" 2>/dev/null
cp REVIEW-DIFF.patch "$FAKE_OUT/diff.patch" 2>/dev/null
env | grep -E '^(GEMINI_API_KEY|GOOGLE_[A-Z_]+)=' | cut -d= -f1 >"$FAKE_OUT/keys.txt"
printf '%s' "$FAKE_RESULT"
"""

FINDING = "1. severity: high\n   a.py:1 `x = 1`\n   The value is wrong.\n   Fix: use 2."


def result(response: str, finished_reason: str | None = None, status: str = "SUCCESS") -> str:
    reply: dict[str, object] = {
        "status": status,
        "response": response,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "duration_seconds": 1,
        "denied_actions": [],
    }
    if finished_reason is not None:
        reply["finished_reason"] = finished_reason
    return json.dumps(reply)


class Run(NamedTuple):
    code: int
    stderr: str
    agents: str
    guide: str | None
    diff: str
    keys: str


def read(path: Path) -> str:
    return path.read_text() if path.exists() else ""


def run(
    tmp: Path,
    response: str,
    standards: Path | None,
    *,
    args: tuple[str, ...] = ("a.py",),
    guide: Path | None = None,
    finished_reason: str | None = None,
    status: str = "SUCCESS",
    extra_env: dict[str, str] | None = None,
) -> Run:
    out = tmp / "out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    env = dict(
        os.environ,
        PATH=f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}",
        FAKE_OUT=str(out),
        FAKE_RESULT=result(response, finished_reason, status),
        TMPDIR=str(tmp),
    )
    for name in ("AGY_REVIEW_GUIDE", "AGY_REVIEW_STANDARDS", *GOOGLE_KEYS):
        env.pop(name, None)
    if standards is not None:
        env["AGY_REVIEW_STANDARDS"] = str(standards)
    if guide is not None:
        env["AGY_REVIEW_GUIDE"] = str(guide)
    env.update(extra_env or {})
    proc = subprocess.run(["bash", str(SCRIPT), *args], cwd=tmp / "repo", capture_output=True, text=True, env=env)
    guide_copy = (out / "guide.md").read_text() if (out / "guide.md").exists() else None
    return Run(proc.returncode, proc.stderr, read(out / "agents.md"), guide_copy, read(out / "diff.patch"), read(out / "keys.txt"))


def main() -> None:
    failures = 0
    with tempfile.TemporaryDirectory() as name:
        tmp = Path(name)
        (tmp / "bin").mkdir()
        fake = tmp / "bin" / "agy"
        fake.write_text(FAKE_AGY)
        fake.chmod(0o755)
        repo = tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        (repo / "a.py").write_text("x = 1\n")
        (repo / "CLAUDE.md").write_text("Repo rule: keep it small.\n")
        standards = tmp / "standards.md"
        standards.write_text("Shared rule: lead with the outcome.\n")
        (tmp / "guides").mkdir()
        (tmp / "guides" / "writing-for-people.md").write_text("People rule: one read.\n")

        review_guide = tmp / "review-guide.md"
        review_guide.write_text("Guide rule: rank by severity.\n")

        empty = run(tmp, "I read the review guide and the project rules.", None)
        empty_code, empty_err = empty.code, empty.stderr
        none_code = run(tmp, "No findings", None).code
        finding_code = run(tmp, FINDING, None).code
        with_std = run(tmp, "No findings", standards).agents
        without_std = run(tmp, "No findings", None).agents
        timed_out = run(tmp, FINDING, None, finished_reason="print_timeout")
        failed = run(tmp, FINDING, None, status="ERROR")
        too_big = run(tmp, FINDING, None, args=("--max-bytes", "5", "a.py"))
        with_guide = run(tmp, "No findings", None, guide=review_guide)
        without_guide = run(tmp, "No findings", None)
        keyed = run(tmp, "No findings", None, extra_env={name: "secret" for name in GOOGLE_KEYS})

        # A diff review needs a commit to diff against, and a change after it.
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "first"], check=True)
        (repo / "a.py").write_text("x = 2\n")
        diff = run(tmp, "No findings", None, args=("--uncommitted",))

    checks = [
        ("reply with no review exits 2", empty_code == 2 and "no findings" in empty_err.lower()),
        ("No findings exits 0", none_code == 0),
        ("a finding exits 0", finding_code == 0),
        ("standards reach AGENTS.md", "Shared rule: lead with the outcome." in with_std and "Repo rule" in with_std),
        ("the writing guide follows the standards", "People rule: one read." in with_std),
        ("no standards without the variable", "Shared rule" not in without_std and "Repo rule" in without_std),
        ("print_timeout exits 2", timed_out.code == 2 and "incomplete" in timed_out.stderr),
        ("a status other than SUCCESS exits 2", failed.code == 2 and "incomplete" in failed.stderr),
        ("input over --max-bytes exits 1", too_big.code == 1 and "--max-bytes" in too_big.stderr),
        ("AGY_REVIEW_GUIDE is copied to REVIEW-GUIDE.md", with_guide.guide == "Guide rule: rank by severity.\n"),
        ("no guide without the variable", without_guide.guide is None),
        ("the Google key variables are unset", keyed.code == 0 and keyed.keys.strip() == ""),
        ("--uncommitted writes the diff", diff.code == 0 and "-x = 1" in diff.diff and "+x = 2" in diff.diff),
    ]
    for name, ok in checks:
        if not ok:
            failures += 1
        print(f"{'ok ' if ok else 'FAIL'} {name}")
    if failures:
        print("empty-reply stderr:", empty_err.strip()[-400:])
    print("FAILURES:" if failures else "ALL PASS", failures or "")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
