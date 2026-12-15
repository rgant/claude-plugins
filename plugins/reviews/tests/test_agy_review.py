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
cp a.py "$FAKE_OUT/a.py" 2>/dev/null
find . -type f -not -name AGENTS.md | sort >"$FAKE_OUT/files.txt"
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
    source: str
    files: str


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
    return Run(
        proc.returncode,
        proc.stderr,
        read(out / "agents.md"),
        guide_copy,
        read(out / "diff.patch"),
        read(out / "keys.txt"),
        read(out / "a.py"),
        read(out / "files.txt"),
    )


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
        (repo / "b.py").write_text("y = 1\n")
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

        # A pull request worktree has its change in commits. --base reviews the commits after the
        # base, and copies each file as HEAD holds it, not as the working tree holds it.
        base = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
        (repo / "b.py").unlink()
        # A change that only deletes files has a diff and no file to copy.
        uncommitted_deletion = run(tmp, "No findings", None, args=("--uncommitted", "b.py"))
        (repo / "caf\u00e9.md").write_text("A non-ASCII name.\n")
        # Git quotes a non-ASCII name unless core.quotePath is false, so force the default.
        quoted = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.quotePath", "GIT_CONFIG_VALUE_0": "true"}
        untracked = run(tmp, "No findings", None, args=("--uncommitted",), extra_env=quoted)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "second"], check=True)
        (repo / "a.py").write_text("x = 3\n")
        committed = run(tmp, "No findings", None, args=("--base", base), extra_env=quoted)
        limited = run(tmp, "No findings", None, args=("--base", base, "a.py"))
        unchanged = run(tmp, "No findings", None, args=("--base", base, "CLAUDE.md"))
        bad_ref = run(tmp, "No findings", None, args=("--base", "no-such-branch"))
        both = run(tmp, "No findings", None, args=("--base", base, "--uncommitted"))
        base_deletion = run(tmp, "No findings", None, args=("--base", base, "b.py"))
        tree = subprocess.run([*git, "rev-parse", "HEAD^{tree}"], check=True, capture_output=True, text=True).stdout.strip()
        not_commit = run(tmp, "No findings", None, args=("--base", tree))
        # A commit with no parent shares no merge base with HEAD, as in a shallow clone.
        orphan = subprocess.run([*git, "commit-tree", tree, "-m", "orphan"], check=True, capture_output=True, text=True).stdout.strip()
        no_merge_base = run(tmp, "No findings", None, args=("--base", orphan))
        named = run(tmp, "No findings", None, args=("caf\u00e9.md",), extra_env=quoted)

    checks = [
        ("reply with no review exits 2", empty_code == 2 and "no findings" in empty_err.lower()),
        ("No findings exits 0", none_code == 0),
        ("a finding exits 0", finding_code == 0),
        ("standards reach AGENTS.md", "Shared rule: lead with the outcome." in with_std and "Repo rule" in with_std),
        ("the writing guide follows the standards", "People rule: one read." in with_std),
        ("no standards without the variable", "Shared rule" not in without_std and "Repo rule" in without_std),
        ("print_timeout exits 2", timed_out.code == 2 and "incomplete" in timed_out.stderr),
        ("a status other than SUCCESS exits 2", failed.code == 2 and "incomplete" in failed.stderr),
        ("input over --max-bytes exits 3", too_big.code == 3 and "--max-bytes" in too_big.stderr),
        ("AGY_REVIEW_GUIDE is copied to REVIEW-GUIDE.md", with_guide.guide == "Guide rule: rank by severity.\n"),
        ("no guide without the variable", without_guide.guide is None),
        ("the Google key variables are unset", keyed.code == 0 and keyed.keys.strip() == ""),
        ("--uncommitted writes the diff", diff.code == 0 and "-x = 1" in diff.diff and "+x = 2" in diff.diff),
        ("--base writes the diff of the commits", committed.code == 0 and "+x = 2" in committed.diff and "x = 3" not in committed.diff),
        ("--base copies the file at HEAD", committed.source == "x = 2\n"),
        ("--base and --uncommitted together exit 1", both.code == 1 and "--base" in both.stderr),
        ("--base copies a non-ASCII name", committed.code == 0 and "./caf\u00e9.md" in committed.files),
        ("--base leaves out a deleted file", "./b.py" not in committed.files and "deleted file" in committed.diff),
        ("paths limit --base", limited.code == 0 and set(limited.files.split()) == {"./REVIEW-DIFF.patch", "./a.py"}),
        ("--base with no change under the paths exits 1", unchanged.code == 1 and "no commits" in unchanged.stderr),
        ("--base with an unknown ref exits 1", bad_ref.code == 1 and "no such commit" in bad_ref.stderr),
        ("--base with a tree, not a commit, exits 1", not_commit.code == 1 and "no such commit" in not_commit.stderr),
        ("--base with no merge base exits 1", no_merge_base.code == 1 and "agy-review: git cannot diff" in no_merge_base.stderr),
        ("--base reviews a change that only deletes files", base_deletion.code == 0 and "deleted file" in base_deletion.diff),
        (
            "--uncommitted reviews a change that only deletes files",
            uncommitted_deletion.code == 0 and "deleted file" in uncommitted_deletion.diff,
        ),
        ("--uncommitted copies a non-ASCII name", untracked.code == 0 and "./caf\u00e9.md" in untracked.files),
        ("a path argument copies a non-ASCII name", named.code == 0 and "./caf\u00e9.md" in named.files),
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
