#!/usr/bin/env python3
"""Regression harness for agy-review.sh, with a fake agy on PATH.

The fake agy saves what the script gives it, and it prints the events that the case sets. So the test
checks the prompt, the permissions and the reading of the reply, with no model call. It does not
check that the real agy obeys the permissions.
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "gemini-review" / "scripts" / "agy-review.sh"

# The script removes each of these, so agy uses the subscription login and never a billed key.
GOOGLE_KEYS = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GOOGLE_APPLICATION_CREDENTIALS",
    "GOOGLE_CLOUD_PROJECT",
    "GOOGLE_CLOUD_QUOTA_PROJECT",
    "GOOGLE_MAPS_API_KEY",
)

# The fake reads its settings from a file next to it.
# The last argument is the prompt. `/usage` asks for the quota, and any other prompt is the review.
FAKE_AGY = """#!/usr/bin/env bash
names="$(env | cut -d= -f1)"
source "$(dirname "$0")/fake.env"
printf '%s\n' "$names" >>"$FAKE_OUT/keys.txt"
prompt="${!#}"
if [[ "$prompt" == /usage ]]; then
  printf '%s' "$FAKE_USAGE"
  exit 0
fi
if [[ "$prompt" == /config ]]; then
  printf '{"command": {"data": {"config": {"model": "Gemini Settings"}}}}'
  exit 0
fi
printf '%s' "$prompt" >"$FAKE_OUT/prompt.txt"
pwd -P >"$FAKE_OUT/cwd.txt"
while (($# > 0)); do
  [[ "$1" == --settings ]] && cp "$2" "$FAKE_OUT/settings.json"
  shift
done
[[ -n "$FAKE_WRITE" ]] && echo changed >"$FAKE_WRITE"
printf '%s' "$FAKE_STDERR" >&2
printf '%s' "$FAKE_EVENTS"
"""

FINDING = "1. severity: high\n   a.py:1 `x = 1`\n   The value is wrong.\n   Fix: use 2."


def events(response: str, finished_reason: str | None, status: str, refused: str) -> str:
    result: dict[str, object] = {
        "status": status,
        "response": response,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "duration_seconds": 1.5,
    }
    if finished_reason is not None:
        result["finished_reason"] = finished_reason
    lines: list[dict[str, object]] = [{"event": "init", "init": {}}]
    if refused:
        denial = f"Permission denied for write_file({refused}). Matches user-configured deny rule."
        message = f'permission check failed for write_file "{refused}": {denial}'
        lines.append({"event": "step_update", "step_update": {"state": "ERROR", "tool_info": {"error": {"message": message}}}})
    lines.append({"event": "result", "result": result})
    return "".join(json.dumps(line) + "\n" for line in lines)


def usage(*fractions: float) -> str:
    groups = [
        {"name": "Gemini Models", "buckets": [{"remaining_fraction": fraction} for fraction in fractions]},
        {"name": "Claude and GPT models", "buckets": [{"remaining_fraction": 0}]},
    ]
    return json.dumps({"command": {"data": {"groups": groups}}})


class Run(NamedTuple):
    code: int
    stderr: str
    prompt: str
    settings: str
    keys: str
    cwd: str
    folder: Path

    def target(self, name: str) -> str:
        return read(self.folder / name)


def read(path: Path) -> str:
    return path.read_text() if path.is_file() else ""


def run(
    tmp: Path,
    response: str,
    *args: str,
    standards: str | None = None,
    guide: Path | None = None,
    finished_reason: str | None = None,
    status: str = "SUCCESS",
    refused: str = "",
    write: Path | None = None,
    quota: str | None = None,
    reply: str | None = None,
    error: str = "",
    cwd: Path | None = None,
    extra_env: dict[str, str] | None = None,
    end: str = "\n\nREVIEW COMPLETE",
) -> Run:
    out = tmp / "out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    env = dict(
        os.environ,
        PATH=f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}",
        TMPDIR=str(tmp),
    )
    fake = {
        "FAKE_OUT": str(out),
        "FAKE_EVENTS": events(response + end, finished_reason, status, refused) if reply is None else reply,
        "FAKE_USAGE": usage(1, 0.5) if quota is None else quota,
        "FAKE_WRITE": str(write or ""),
        "FAKE_STDERR": error,
    }
    (tmp / "bin" / "fake.env").write_text("".join(f"{name}={shlex.quote(value)}\n" for name, value in fake.items()))
    for name in ("AGY_REVIEW_GUIDE", "AGY_REVIEW_STANDARDS", *GOOGLE_KEYS):
        env.pop(name, None)
    if standards is not None:
        env["AGY_REVIEW_STANDARDS"] = standards
    if guide is not None:
        env["AGY_REVIEW_GUIDE"] = str(guide)
    env.update(extra_env or {})
    proc = subprocess.run(
        ["bash", str(SCRIPT), *(args or ("a.py",))], cwd=cwd or tmp / "repo", capture_output=True, text=True, env=env, check=False
    )
    lines = proc.stdout.splitlines()
    return Run(
        proc.returncode,
        proc.stderr,
        read(out / "prompt.txt"),
        read(out / "settings.json"),
        read(out / "keys.txt"),
        read(out / "cwd.txt").strip(),
        Path(lines[-1]) if lines else tmp / "no-run-folder",
    )


def main() -> None:
    failures = 0
    with tempfile.TemporaryDirectory() as name:
        # macOS links /var to /private/var, and the script prints physical paths.
        tmp = Path(name).resolve()
        (tmp / "bin").mkdir()
        fake = tmp / "bin" / "agy"
        fake.write_text(FAKE_AGY)
        fake.chmod(0o755)
        (tmp / "home").mkdir()
        # The developer's own Git config and ignore file must not change what a commit or a list holds.
        os.environ["HOME"] = str(tmp / "home")
        os.environ.pop("XDG_CONFIG_HOME", None)
        repo = tmp / "repo"
        repo.mkdir()
        (repo / "a.py").write_text("x = 1\n")
        (repo / "b.py").write_text("y = 1\n")
        (repo / "CLAUDE.md").write_text("Repo rule: keep it small.\n")
        (repo / ".gitignore").write_text(".env.local\ncache/\n")
        (repo / ".env.local").write_text("KEY=1\n")
        (repo / "cache").mkdir()
        (repo / "cache" / "x").write_text("x\n")
        standards = tmp / "standards.md"
        standards.write_text("Shared rule: lead with the outcome.\n")
        (tmp / "guides").mkdir()
        (tmp / "guides" / "writing-for-people.md").write_text("People rule: one read.\n")
        code = tmp / "code" / "core.md"
        code.parent.mkdir()
        code.write_text("Code rule: one form.\n")
        guide = tmp / "review-guide.md"
        guide.write_text("Guide rule: rank by severity.\n")

        outside = run(tmp, "No findings", cwd=tmp)
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "first"], check=True)
        base = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()

        plain = run(tmp, "No findings")
        settings = json.loads(plain.settings)
        finding = run(tmp, FINDING)
        unlabeled = run(tmp, "### 1. Medium: `a.py`, line 1\n\nThe value is wrong.")
        ruled = run(tmp, "No findings", standards=f":{standards}::{code}", guide=guide)
        lost_standards = run(tmp, "No findings", standards=f"{standards}:{tmp / 'absent.md'}")
        lost_guide = run(tmp, "No findings", guide=tmp / "absent.md")
        keyed = run(tmp, "No findings", extra_env={name: "secret" for name in (*GOOGLE_KEYS, "OTHER")})
        ignored = run(tmp, "No findings", ".env.local")

        marked = run(tmp, FINDING, "--model", "Gemini Named", "a.py", end="\n\n**REVIEW COMPLETE**\n\n")
        # The word "high-level" alone looks like a rating, and only the missing end line shows the fault.
        early = run(tmp, "I will start by reading the high-level design of the script.", end="")
        fenced = run(tmp, FINDING, end="\n\n```\nREVIEW COMPLETE\n```\n")
        middle = run(tmp, "I will write REVIEW COMPLETE after the high findings.", end="")
        empty = run(tmp, "I read the review guide and the project rules.")
        timed_out = run(tmp, FINDING, finished_reason="print_timeout")
        failed = run(tmp, "", status="ERROR", error="warning: x\nerror: The model is overloaded.\n")
        # The error that agy printed when the quota ran out, cut after the reset time.
        used_up = run(tmp, "", status="ERROR", error="error: Individual quota reached. Resets in 5h.\n")
        used_up_code = run(tmp, "", reply="not json\n", error='AGY_ERROR: {"status":"RESOURCE_EXHAUSTED"}\n')
        no_result = run(tmp, "", reply="not json\n")
        too_big = run(tmp, FINDING, "--max-bytes", "5", "a.py")
        low = run(tmp, FINDING, quota=usage(0.9, 0.099))
        low_allowed = run(tmp, FINDING, "--min-quota", "9", "a.py", quota=usage(0.9, 0.099))
        no_quota = run(tmp, FINDING, quota="not json")

        refused = run(tmp, FINDING, refused=str(repo / "a.py"))
        wrote_new = run(tmp, FINDING, write=repo / "new.py")
        # The file is untracked before and after this run, so only its content shows the write.
        rewrote_new = run(tmp, FINDING, write=repo / "new.py")
        (repo / "new.py").write_text("other\n")
        rewrote_other = run(tmp, FINDING, write=repo / "new.py")
        (repo / "new.py").unlink()
        # Git lists a nested repo as a folder, and `shasum` fails on a folder and on a broken link.
        subprocess.run(["git", "init", "-q", str(repo / "nested")], check=True)
        (repo / "broken").symlink_to(tmp / "absent")
        odd_files = run(tmp, FINDING)
        shutil.rmtree(repo / "nested")
        (repo / "broken").unlink()

        # Git quotes a non-ASCII name unless core.quotePath is false, so force the default.
        quoted = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.quotePath", "GIT_CONFIG_VALUE_0": "true"}
        (repo / "a.py").write_text("x = 2\n")
        (repo / "caf\u00e9.md").write_text("A non-ASCII name.\n")
        uncommitted = run(tmp, "No findings", "--uncommitted", extra_env=quoted)
        uncommitted_big = run(tmp, "No findings", "--uncommitted", "--max-bytes", "10", "caf\u00e9.md")
        named = run(tmp, "No findings", "caf\u00e9.md", extra_env=quoted)
        (repo / "b.py").unlink()
        uncommitted_deletion = run(tmp, "No findings", "--uncommitted", "b.py")

        # A pull request worktree has its change in commits.
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "second"], check=True)
        linked = tmp / "linked"
        subprocess.run([*git, "worktree", "add", "-q", "--detach", str(linked)], check=True)
        committed = run(tmp, "No findings", "--base", base, cwd=linked)
        # A base branch that moved on holds a commit that is not in the pull request.
        moved = tmp / "moved"
        subprocess.run([*git, "worktree", "add", "-q", "-b", "moved", str(moved), base], check=True)
        (moved / "c.py").write_text("z = 1\n")
        subprocess.run(["git", "-C", str(moved), *git[3:], "add", "c.py"], check=True)
        subprocess.run(["git", "-C", str(moved), *git[3:], "commit", "-q", "-m", "on the base"], check=True)
        diverged = run(tmp, "No findings", "--base", "moved")
        limited = run(tmp, "No findings", "--base", base, "a.py")
        unchanged = run(tmp, "No findings", "--base", base, "CLAUDE.md")
        bad_ref = run(tmp, "No findings", "--base", "no-such-branch")
        both = run(tmp, "No findings", "--base", base, "--uncommitted")
        nothing = run(tmp, "No findings", "--uncommitted")
        (repo / "a.py").write_text("x = 3\n")
        dirty = run(tmp, "No findings", "--base", base)
        tree = subprocess.run([*git, "rev-parse", "HEAD^{tree}"], check=True, capture_output=True, text=True).stdout.strip()
        not_commit = run(tmp, "No findings", "--base", tree)
        # A commit with no parent shares no merge base with HEAD, as in a shallow clone.
        orphan = subprocess.run([*git, "commit-tree", tree, "-m", "orphan"], check=True, capture_output=True, text=True).stdout.strip()
        no_merge_base = run(tmp, "No findings", "--base", orphan)

        diff = "REVIEW-DIFF.patch"
        checks = [
            ("outside a git repo exits 1", outside.code == 1 and "inside a git repo" in outside.stderr),
            ("agy starts in the repo", (plain.cwd, committed.cwd) == (str(repo), str(linked))),
            ("the prompt names the repo", f"the git repo at {repo}." in plain.prompt),
            (
                "edits and MCP calls are denied, and nothing else",
                settings["permissions"]["deny"] == ["write_file(*)", "edit_file(*)", "mcp(*)"],
            ),
            ("the run needs no approval", settings["permissions"]["allow"] == ["command(*)", "read_file(*)"]),
            ("the mode is not auto, and no credits are spent", (settings["agentMode"], settings["useG1Credits"]) == ("", False)),
            ("an ignored target exits 1", ignored.code == 1 and "Git ignores" in ignored.stderr),
            ("No findings exits 0", plain.code == 0 and plain.target("review.md") == "No findings\n\nREVIEW COMPLETE\n"),
            ("a finding exits 0", finding.code == 0 and "WARNING" not in finding.stderr and "tried to edit" not in finding.stderr),
            ("a finding with no severity label exits 0", unlabeled.code == 0),
            ("CLAUDE.md reaches the prompt", "Repo rule: keep it small." in plain.prompt and "Shared rule" not in plain.prompt),
            (
                "the standards and the guide reach the prompt",
                all(
                    rule in ruled.prompt
                    for rule in ("Shared rule: lead", "People rule: one read.", "Code rule: one form.", "Guide rule: rank")
                ),
            ),
            (
                "a missing rules file exits 1",
                all(
                    lost.code == 1 and f"agy-review: no rules file: {tmp / 'absent.md'}\n" in lost.stderr
                    for lost in (lost_standards, lost_guide)
                ),
            ),
            (
                "agy gets the environment without a Google key",
                "OTHER" in keyed.keys.split() and not set(GOOGLE_KEYS) & set(keyed.keys.split()),
            ),
            ("an end line in bold exits 0", marked.code == 0),
            ("an end line in a fence exits 0", fenced.code == 0),
            ("the script names the model", "model: Gemini Named\n" in marked.stderr and "model: Gemini Settings\n" in plain.stderr),
            ("a reply with no end line exits 2", early.code == 2 and "Gemini stopped before it gave a result" in early.stderr),
            ("an end line inside a sentence exits 2", middle.code == 2 and "Gemini stopped before it gave a result" in middle.stderr),
            ("reply with no review exits 2", empty.code == 2 and "Gemini stopped before it gave a result" in empty.stderr),
            ("print_timeout exits 2", timed_out.code == 2 and "finished_reason: print_timeout" in timed_out.stderr),
            ("a failed run exits 2 with the agy error", failed.code == 2 and "\nerror: The model is overloaded." in failed.stderr),
            (
                "a quota that runs out during the review exits 4 with the reset time",
                used_up.code == 4 and "the quota ran out.\nerror: Individual quota reached. Resets in 5h." in used_up.stderr,
            ),
            ("a quota code with no error line exits 4", used_up_code.code == 4 and "the quota ran out." in used_up_code.stderr),
            ("a run with no result exits 2", no_result.code == 2 and "no result" in no_result.stderr),
            ("a target over --max-bytes exits 3", too_big.code == 3 and "--max-bytes limit of 5" in too_big.stderr and not too_big.prompt),
            ("a low quota exits 4 with no review", low.code == 4 and "9 percent" in low.stderr and not low.prompt),
            ("--min-quota lowers the limit", low_allowed.code == 0),
            ("an unreadable quota does not stop the review", no_quota.code == 0 and "agy gave no quota" in no_quota.stderr),
            ("a refused edit is reported", refused.code == 0 and f"agy refused: write_file({repo}/a.py)" in refused.stderr),
            ("a new file is reported", wrote_new.code == 0 and "the repo changed" in wrote_new.stderr),
            ("a write of the same content is no change", "the repo changed" not in rewrote_new.stderr),
            ("a change in an untracked file is reported", "the repo changed" in rewrote_other.stderr),
            ("a nested repo and a broken link do not stop the review", odd_files.code == 0 and "WARNING" not in odd_files.stderr),
            ("--uncommitted writes the diff", "-x = 1\n+x = 2" in uncommitted.target(diff)),
            ("--uncommitted lists an untracked non-ASCII name", uncommitted.target("files.txt") == "caf\u00e9.md\n"),
            ("--uncommitted counts the size of an untracked file", uncommitted_big.code == 3),
            ("--uncommitted takes a deleted file", uncommitted_deletion.code == 0 and "deleted file" in uncommitted_deletion.target(diff)),
            ("--uncommitted with no change exits 1", nothing.code == 1 and "no uncommitted changes" in nothing.stderr),
            ("a path argument takes a non-ASCII name", named.code == 0 and named.target("files.txt") == "caf\u00e9.md\n"),
            ("--base names the worktree", committed.code == 0 and f"the git repo at {linked}." in committed.prompt),
            ("--base writes the diff of the commits", "+x = 2" in committed.target(diff) and "deleted file" in committed.target(diff)),
            ("--base in a clean worktree gives no warning", "working tree" not in committed.stderr),
            ("--base with a dirty tree says so", dirty.code == 0 and "working tree" in dirty.stderr and "x = 3" not in dirty.target(diff)),
            ("--base leaves out a commit of the base", "+x = 2" in diverged.target(diff) and "c.py" not in diverged.target(diff)),
            ("paths limit --base", "a.py" in limited.target(diff) and "b.py" not in limited.target(diff)),
            ("--base with no change under the paths exits 1", unchanged.code == 1 and "no commits" in unchanged.stderr),
            ("--base with an unknown ref exits 1", bad_ref.code == 1 and "no such commit" in bad_ref.stderr),
            ("--base with a tree, not a commit, exits 1", not_commit.code == 1 and "no such commit" in not_commit.stderr),
            ("--base with no merge base exits 1", no_merge_base.code == 1 and "agy-review: git cannot diff" in no_merge_base.stderr),
            ("--base and --uncommitted together exit 1", both.code == 1 and "not both" in both.stderr),
        ]
    for name, ok in checks:
        if not ok:
            failures += 1
        print(f"{'ok ' if ok else 'FAIL'} {name}")
    if failures:
        print("plain run stderr:", plain.stderr.strip()[-400:])
    print("FAILURES:" if failures else "ALL PASS", failures or "")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
