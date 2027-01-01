#!/usr/bin/env python3
"""Regression harness for codex-review.sh, with a fake codex on PATH.

The fake codex saves what the script gives it, and it prints the events that the case sets. So the test
checks the choice of the account, the target and the reading of the reply, with no model call. It does
not check that the real codex obeys the sandbox or the workspace lock.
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

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "codex-review" / "scripts" / "codex-review.sh"

# The script removes each of these, so codex uses only the ChatGPT login and the OpenAI server.
KEYS = ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "OPENAI_BASE_URL")

# The fake reads its settings from a file next to it. A review leaves prompt.txt, so a case can check
# that no review started.
FAKE_CODEX = """#!/usr/bin/env bash
source "$(dirname "$0")/fake.env"
[[ "$1 $2" == "login status" ]] && exit "$FAKE_LOGIN"
printf '%s\n' "$CODEX_HOME" >"$FAKE_OUT/home.txt"
env | cut -d= -f1 >"$FAKE_OUT/keys.txt"
printf '%s\n' "$*" >"$FAKE_OUT/args.txt"
cat >"$FAKE_OUT/prompt.txt"
while (($# > 0)); do
  [[ "$1" == -o ]] && printf '%s' "$FAKE_REVIEW" >"$2"
  shift
done
printf '%s' "$FAKE_STDERR" >&2
printf '%s' "$FAKE_EVENTS"
exit "$FAKE_EXIT"
"""

DONE = json.dumps({"type": "turn.completed"}) + "\n"
LIMIT = json.dumps({"type": "turn.failed", "error": {"message": "You hit your usage limit."}}) + "\n"
DIFF = "REVIEW-DIFF.patch"


class Run(NamedTuple):
    code: int
    stderr: str
    prompt: str
    args: str
    home: str
    keys: list[str]
    folder: Path

    def target(self, name: str) -> str:
        return read(self.folder / name)

    def stopped(self, message: str) -> bool:
        """The script gave this error, and it started no review."""
        return self.code == 1 and f"codex-review: {message}" in self.stderr and not self.prompt


def read(path: Path) -> str:
    return path.read_text() if path.is_file() else ""


def run(
    tmp: Path,
    *args: str,
    review: str = "No findings",
    events: str = DONE,
    error: str = "",
    exit_code: int = 0,
    login: int = 0,
    cwd: Path | None = None,
    extra_env: dict[str, str] | None = None,
) -> Run:
    out = tmp / "out"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    fake = {
        "FAKE_OUT": str(out),
        "FAKE_REVIEW": review,
        "FAKE_EVENTS": events,
        "FAKE_STDERR": error,
        "FAKE_EXIT": str(exit_code),
        "FAKE_LOGIN": str(login),
    }
    (tmp / "bin" / "fake.env").write_text("".join(f"{name}={shlex.quote(value)}\n" for name, value in fake.items()))
    env = dict(os.environ, PATH=f"{tmp / 'bin'}{os.pathsep}{os.environ['PATH']}", TMPDIR=str(tmp))
    for name in ("CODEX_REVIEW_GUIDE", "CODEX_REVIEW_STANDARDS", "CODEX_HOME", *KEYS):
        env.pop(name, None)
    env.update(extra_env or {})
    proc = subprocess.run(["bash", str(SCRIPT), *args], cwd=cwd or tmp / "repo", capture_output=True, text=True, env=env, check=False)
    lines = proc.stdout.splitlines()
    return Run(
        proc.returncode,
        proc.stderr,
        read(out / "prompt.txt"),
        read(out / "args.txt"),
        read(out / "home.txt").strip(),
        read(out / "keys.txt").split(),
        Path(lines[-1]) if lines else tmp / "no-run-folder",
    )


def codex_home(folder: Path, workspace: str) -> Path:
    folder.mkdir()
    (folder / "config.toml").write_text(f'forced_login_method = "chatgpt"\nforced_chatgpt_workspace_id = "{workspace}"\n')
    (folder / "auth.json").write_text(json.dumps({"tokens": {"account_id": workspace}}))
    (folder / "AGENTS.md").write_text("User rule.\n")
    return folder


def account_checks(tmp: Path, git: list[str], work: Path, personal: Path, accounts: Path) -> list[tuple[str, bool]]:
    """Each repo must get its own account, or no review."""

    def at(url: str) -> Run:
        subprocess.run([*git, "remote", "set-url", "origin", url], check=True)
        return run(tmp, "a.py")

    checks: list[tuple[str, bool]] = []
    for url in (
        "git@github.com:Work-Org/app.git",
        "https://github.com/work-org/app",
        "https://user:secret@github.com/Work-Org/app.git",
        "ssh://git@github.com:22/Work-Org/app.git",
    ):
        checks.append((f"{url} uses the work account", at(url).home == str(work)))
    checks.append(("a longer entry wins over its owner", at("git@github.com:work-org/blog.git").home == str(personal)))
    checks.append(("a repo name that starts with an entry does not match it", at("git@github.com:work-org/blog-two.git").home == str(work)))
    for url in (
        "git@github.com:work-org-other/app.git",
        "git@gitlab.com:work-org/app.git",
        "git@example.com:github.com/work-org/app.git",
        # The owner is `2024`, not a port, so the repo name `work-org` must not match the owner entry.
        "git@github.com:2024/work-org.git",
        "ssh://git@github.com:22/2024/work-org.git",
    ):
        remote = at(url)
        checks.append((f"{url} gets no review", remote.code == 1 and "no Codex account for" in remote.stderr and not remote.prompt))
    subprocess.run([*git, "remote", "set-url", "origin", "git@github.com:work-org/app.git"], check=True)

    forced = run(tmp, "a.py", extra_env={"CODEX_HOME": str(personal)})
    checks.append(("CODEX_HOME in the environment does not change the account", forced.home == str(work)))
    keyed = run(tmp, "a.py", extra_env={name: "secret" for name in (*KEYS, "OTHER")})
    checks.append(("codex gets no API key", "OTHER" in keyed.keys and not set(KEYS) & set(keyed.keys)))
    checked = run(tmp, "--check-account")
    checks.append(
        ("--check-account names the home and starts no review", checked.code == 0 and str(work) in checked.stderr and not checked.prompt)
    )
    checks.append(("no login stops", run(tmp, "a.py", login=1).stopped("no Codex login in")))

    config = work / "config.toml"
    kept = config.read_text()
    config.write_text('forced_login_method = "chatgpt"\n')
    checks.append(("no workspace lock stops", run(tmp, "a.py").stopped(f"{config} must set forced_chatgpt_workspace_id")))
    config.write_text('forced_login_method = "chatgpt"\n[other]\nforced_chatgpt_workspace_id = "ws-work"\n')
    checks.append(("a lock under a table is no lock", run(tmp, "a.py").stopped(f"{config} must set forced_chatgpt_workspace_id")))
    config.write_text('forced_chatgpt_workspace_id = "ws-work"\n')
    checks.append(("no login method stops", run(tmp, "a.py").stopped(f"{config} must set forced_login_method")))
    config.write_text(kept)

    auth = work / "auth.json"
    kept = auth.read_text()
    auth.write_text(json.dumps({"tokens": {"account_id": "ws-personal"}}))
    checks.append(("a login to another workspace stops", run(tmp, "a.py").stopped(f"the login in {work} is not for the workspace")))
    auth.unlink()
    checks.append(("a login that the script cannot read stops", run(tmp, "a.py").stopped(f"cannot read the account ID in {auth}")))
    auth.write_text(kept)

    (work / "AGENTS.md").unlink()
    (work / "AGENTS.md").symlink_to(tmp / "absent")
    checks.append(("a broken AGENTS.md link stops", run(tmp, "a.py").stopped(f"no rules file: {work / 'AGENTS.md'}")))
    (work / "AGENTS.md").unlink()
    (work / "AGENTS.md").write_text("User rule.\n")

    kept = accounts.read_text()
    accounts.write_text(kept.rstrip("\n"))
    unended = at("git@github.com:work-org/blog.git")
    checks.append(("the last entry counts when the accounts file has no final newline", unended.home == str(personal)))
    at("git@github.com:work-org/app.git")
    accounts.write_text(f"{kept}https://github.com/work-org {personal}\n")
    twice = run(tmp, "a.py")
    checks.append(("two homes for one entry stop", twice.stopped("github.com/work-org has two Codex homes in")))
    at("git@github.com:work-org/blog.git")
    longer = run(tmp, "a.py")
    checks.append(("a longer entry wins over two homes for its owner", longer.home == str(personal)))
    at("git@github.com:work-org/app.git")
    accounts.write_text(f"{kept}github.com/work-org/ ~/codex work\n")
    checks.append(("the same line twice is one entry", run(tmp, "a.py").home == str(work)))
    accounts.write_text("github.com/work-org/ ../home/codex work\n")
    checks.append(("a relative Codex home stops", run(tmp, "a.py").stopped("the Codex home must start with / or ~/: ../home/codex work")))
    accounts.unlink()
    checks.append(("no accounts file stops", run(tmp, "a.py").stopped(f"no accounts file: {accounts}")))
    accounts.write_text(kept)
    subprocess.run([*git, "remote", "rename", "origin", "upstream"], check=True)
    checks.append(("no origin remote stops", run(tmp, "a.py").stopped("this repo has no origin remote")))
    subprocess.run([*git, "remote", "rename", "upstream", "origin"], check=True)
    return checks


def target_checks(tmp: Path, git: list[str], repo: Path) -> list[tuple[str, bool]]:
    base = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    nothing = run(tmp, "--uncommitted")
    (repo / "a.py").write_text("x = 2\n")
    (repo / "caf\u00e9.md").write_text("A non-ASCII name.\n")
    (repo / "sub" / "gone.py").unlink()
    (repo / "sub").rmdir()
    whole = run(tmp, "--uncommitted")
    root_slash = run(tmp, "--uncommitted", f"{repo}/")
    root_plain = run(tmp, "--uncommitted", str(repo))
    limited = run(tmp, "--uncommitted", "a.py")
    deleted = run(tmp, "--uncommitted", "sub/gone.py")
    deleted_folder = run(tmp, "--uncommitted", "sub/")
    empty = run(tmp)
    checks = [
        ("--uncommitted with no change stops", nothing.stopped("no uncommitted changes to review")),
        ("--uncommitted writes the diff", "-x = 1\n+x = 2" in whole.target(DIFF) and "gone.py" in whole.target(DIFF)),
        ("--uncommitted lists an untracked non-ASCII name", whole.target("files.txt") == "caf\u00e9.md\n"),
        (
            "the repo root is a path, with and without a slash",
            root_slash.target(DIFF) == root_plain.target(DIFF) == whole.target(DIFF) != "",
        ),
        ("a path limits the diff", "a.py" in limited.target(DIFF) and "gone.py" not in limited.target(DIFF)),
        ("a deleted file is a path", "gone.py" in deleted.target(DIFF) and "a.py" not in deleted.target(DIFF)),
        ("a deleted folder is a path", "gone.py" in deleted_folder.target(DIFF)),
        ("a mistyped path in a diff review stops", run(tmp, "--uncommitted", "a.py", "nope/x.py").stopped("no such path: nope/x.py")),
        ("a mistyped path in a full review stops", run(tmp, "nope.py").stopped("no such path: nope.py")),
        ("a path is not a pattern", run(tmp, "--uncommitted", "*.py").stopped("no such path: *.py")),
        ("the parent folder stops", run(tmp, "../").stopped(f"path is outside {repo}: ../")),
        ("an absolute path that leaves the repo stops", run(tmp, f"{repo}/../out").stopped(f"path is outside {repo}: ")),
        ("a deleted path that leaves the repo stops", run(tmp, "--uncommitted", "nope/../../x").stopped(f"path is outside {repo}: ")),
        ("an ignored file stops", run(tmp, ".env.local").stopped("the paths hold no files to review")),
        ("--uncommitted with --base stops", run(tmp, "--base", base, "--uncommitted").stopped("use --uncommitted or --base, not both")),
        ("--base with an unknown ref stops", run(tmp, "--base", "nope").stopped("no such commit: nope")),
        ("--base with no commit after it stops", run(tmp, "--base", base).stopped(f"no commits after {base} change these paths")),
        ("--focus with an option for its value stops", run(tmp, "--uncommitted", "--focus", "--help").stopped("--focus needs a value")),
        ("an empty command stops", empty.code == 1 and empty.stderr.startswith("Usage: codex-review.sh ") and not empty.prompt),
    ]
    (repo / "docs").mkdir()
    (repo / "docs" / "d.md").write_text("Text.\n")
    checks.append(("a path is relative to the working folder", run(tmp, "d.md", cwd=repo / "docs").target("files.txt") == "docs/d.md\n"))

    # Git accepts this branch name, and a shell would run `id` from it.
    subprocess.run([*git, "branch", "feature;id;#", base], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "second"], check=True)
    committed = run(tmp, "--base", "feature;id;#")
    checks.append(("--base takes a branch name with shell characters", committed.code == 0 and "+x = 2" in committed.target(DIFF)))
    checks.append(("--base in a clean tree gives no warning", "working tree" not in committed.stderr))
    checks.append(("--base takes a path that the commits deleted", "gone.py" in run(tmp, "--base", base, "sub/gone.py").target(DIFF)))
    (repo / "a.py").write_text("x = 3\n")
    dirty = run(tmp, "--base", base)
    checks.append(("--base with a dirty tree says so", "working tree" in dirty.stderr and "x = 3" not in dirty.target(DIFF)))
    return checks


def content_checks(tmp: Path, git: list[str], repo: Path) -> list[tuple[str, bool]]:
    """The target must hold only the text of this repo, as Git stores it."""

    def config(name: str, value: str) -> None:
        subprocess.run([*git, "config", name, value], check=True)

    (repo / ".gitattributes").write_text("*.enc diff=decrypt\n")
    (repo / "secret.enc").write_text("ENC one\n")
    subprocess.run([*git, "add", ".gitattributes", "secret.enc"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "secret"], check=True)
    (repo / "secret.enc").write_text("ENC two\n")
    config("diff.decrypt.textconv", "sed s/ENC/PLAIN/")
    config("color.diff", "always")
    config("diff.external", "/bin/echo")
    subprocess.run([*git, "add", "secret.enc"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "secret two"], check=True)
    committed = run(tmp, "--base", "HEAD~1", "secret.enc").target(DIFF)
    (repo / "secret.enc").write_text("ENC three\n")
    changed = run(tmp, "--uncommitted", "secret.enc").target(DIFF)

    (tmp / "outside.txt").write_text("Other client.\n")
    (repo / "out.txt").symlink_to(tmp / "outside.txt")
    (repo / "broken.txt").symlink_to(tmp / "absent")
    (repo / "in.txt").symlink_to(repo / "a.py")
    nested = repo / "nested"
    subprocess.run(["git", "init", "-q", str(nested)], check=True)
    (nested / "other.py").write_text("z = 1\n")
    untracked = run(tmp, "--uncommitted")
    listed = untracked.target("files.txt").split("\n")
    alone = run(tmp, "nested")
    in_nested = [*git[:2], str(nested), *git[3:]]
    subprocess.run([*in_nested, "add", "."], check=True)
    subprocess.run([*in_nested, "commit", "-q", "-m", "nested"], check=True)
    subprocess.run([*git, "-c", "advice.addEmbeddedRepo=false", "add", "nested"], check=True)
    submodule = run(tmp, ".").target("files.txt").split("\n")
    return [
        ("--base ignores textconv, color and an external diff", "\n-ENC one\n+ENC two\n" in committed),
        ("--uncommitted ignores textconv, color and an external diff", "\n-ENC two\n+ENC three\n" in changed),
        ("a link inside the repo is listed", "in.txt" in listed),
        ("a link out of the repo is not listed", "out.txt" not in listed and "codex-review: skipped out.txt" in untracked.stderr),
        ("a broken link is not listed", "broken.txt" not in listed),
        ("a nested repo is not listed", "nested/" not in listed and "codex-review: skipped nested/" in untracked.stderr),
        ("a review of only a nested repo stops", alone.stopped("the paths hold no files to review")),
        ("a submodule is not listed", "a.py" in submodule and "nested" not in submodule),
    ]


def review_checks(tmp: Path) -> list[tuple[str, bool]]:
    standards = tmp / "standards.md"
    standards.write_text("Shared rule.\n")
    (tmp / "guides").mkdir()
    (tmp / "guides" / "writing-for-people.md").write_text("People rule.\n")
    code = tmp / "code" / "core.md"
    code.parent.mkdir()
    code.write_text("Code rule.\n")
    guide = tmp / "guide.md"
    guide.write_text("Guide rule.\n")
    plain = run(tmp, "a.py")
    ruled = run(tmp, "a.py", extra_env={"CODEX_REVIEW_STANDARDS": f":{standards}::{code}", "CODEX_REVIEW_GUIDE": str(guide)})
    lost = run(tmp, "a.py", extra_env={"CODEX_REVIEW_GUIDE": str(tmp / "absent.md")})
    chosen = run(tmp, "--model", "m1", "--effort", "low", "--focus", "check the retry", "a.py")
    limit = run(tmp, "a.py", review="", events=LIMIT, exit_code=1, error="Reading additional input from stdin.\n")
    unfinished = run(tmp, "a.py", review="I will start.", events="")
    return [
        ("a review exits 0", plain.code == 0 and plain.target("review.md") == "No findings"),
        ("the sandbox is read-only and the effort is high", "--sandbox read-only" in plain.args and "--effort high" in plain.args),
        (
            "--model, --effort and --focus reach codex",
            "--effort low" in chosen.args and "--model m1" in chosen.args and "check the retry" in chosen.prompt,
        ),
        ("CLAUDE.md reaches the prompt", "Repo rule." in plain.prompt and "Shared rule." not in plain.prompt),
        (
            "the standards and the guide reach the prompt",
            all(rule in ruled.prompt for rule in ("Shared rule.", "People rule.", "Code rule.", "Guide rule.")),
        ),
        ("a missing guide stops", lost.stopped(f"no rules file: {tmp / 'absent.md'}")),
        (
            "a failed run exits 2 with the cause",
            limit.code == 2 and "You hit your usage limit." in limit.stderr and "Reading" not in limit.stderr,
        ),
        ("a failure with no event prints stderr", "boom" in run(tmp, "a.py", review="", events="", exit_code=1, error="boom\n").stderr),
        ("a run that did not finish exits 2", unfinished.code == 2),
        ("an empty review exits 2", run(tmp, "a.py", review="").code == 2),
    ]


def main() -> None:
    with tempfile.TemporaryDirectory() as name:
        # macOS links /var to /private/var, and the script prints physical paths.
        tmp = Path(name).resolve()
        (tmp / "bin").mkdir()
        fake = tmp / "bin" / "codex"
        fake.write_text(FAKE_CODEX)
        fake.chmod(0o755)
        home = tmp / "home"
        home.mkdir()
        # The developer's own Git config and accounts file must not change a result.
        os.environ["HOME"] = str(home)
        os.environ.pop("XDG_CONFIG_HOME", None)
        work = codex_home(home / "codex work", "ws-work")
        personal = codex_home(tmp / "codex-personal", "ws-personal")
        accounts = home / ".config" / "codex-review" / "accounts"
        accounts.parent.mkdir(parents=True)
        entries = ["# owner or repo, then the Codex home", "", "github.com/Work-Org/ ~/codex work", f"github.com/work-org/blog {personal}"]
        accounts.write_text("\n".join(entries) + "\n")

        repo = tmp / "repo"
        (repo / "sub").mkdir(parents=True)
        (repo / "a.py").write_text("x = 1\n")
        (repo / "sub" / "gone.py").write_text("y = 1\n")
        (repo / "CLAUDE.md").write_text("Repo rule.\n")
        (repo / ".gitignore").write_text(".env.local\n")
        (repo / ".env.local").write_text("KEY=1\n")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run([*git, "remote", "add", "origin", "git@github.com:work-org/app.git"], check=True)
        subprocess.run([*git, "add", "."], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "first"], check=True)

        outside = run(tmp, "a.py", cwd=tmp)
        checks = [("outside a git repo stops", outside.stopped("run this inside a git repo"))]
        checks += account_checks(tmp, git, work, personal, accounts)
        checks += review_checks(tmp)
        checks += target_checks(tmp, git, repo)
        checks += content_checks(tmp, git, repo)

    failures = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"{'ok ' if ok else 'FAIL'} {name}")
    print("FAILURES:" if failures else "ALL PASS", len(failures) or "")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
