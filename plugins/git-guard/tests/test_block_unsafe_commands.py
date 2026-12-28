#!/usr/bin/env python3
"""Run the command in hooks.json through a shell, the way Claude Code runs it, on each case.

The plugin root holds a space, because a teammate's home folder can hold one. A blocked command must
exit 2 with its own reason on stderr, because Claude Code blocks a call only on that code. Each other
command must exit 0. A hook that cannot run must also exit 2, or the guard would be off with no sign.

Run: uv run --no-project --python ">=3.14" plugins/git-guard/tests/test_block_unsafe_commands.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

G = "git"  # A literal git verb in a shell command that writes this file would trip the hook.

REASONS = {"BLOCKED: that git subcommand ": "BLOCK", "BLOCKED: --writebaseline ": "BASELINE"}


def hook_command(plugin_root: Path) -> str:
    config = json.loads((plugin_root / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    commands = [hook["command"] for group in config["hooks"]["PreToolUse"] for hook in group["hooks"]]
    if len(commands) != 1:
        sys.exit(f"FAIL: PreToolUse commands: {commands}")
    return commands[0]


def run_hook(plugin_root: Path, stdin: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["/bin/sh", "-c", hook_command(plugin_root)],
        input=stdin,
        env=dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin_root), **env),
        capture_output=True,
        text=True,
        check=False,
    )


def run(plugin_root: Path, command: str) -> str:
    done = run_hook(plugin_root, json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}))
    if done.returncode == 0:
        return "pass"
    reasons = [result for start, result in REASONS.items() if done.stderr.startswith(start)]
    return reasons[0] if done.returncode == 2 and reasons else f"exit {done.returncode}: {done.stderr.strip()}"


CASES: list[tuple[str, str, str]] = [
    ("apply to working tree", f"{G} apply fix.patch", "pass"),
    ("apply reverse", f"{G} apply -R fix.patch", "pass"),
    ("apply check", f"{G} apply --check fix.patch", "pass"),
    ("apply --index", f"{G} apply --index fix.patch", "BLOCK"),
    ("apply --cached", f"{G} apply --cached fix.patch", "BLOCK"),
    ("apply --3way", f"{G} apply --3way fix.patch", "BLOCK"),
    ("apply -3", f"{G} apply -3 fix.patch", "BLOCK"),
    ("apply -N", f"{G} apply -N fix.patch", "BLOCK"),
    ("apply --intent-to-add", f"{G} apply --intent-to-add fix.patch", "BLOCK"),
    ("apply then commit", f"{G} apply fix.patch && {G} commit -m x", "BLOCK"),
    ("am", f"{G} am fix.patch", "BLOCK"),
    ("add", f"{G} add file.txt", "BLOCK"),
    ("diff", f"{G} diff HEAD", "pass"),
    ("quoted heredoc data", f"python3 - <<'EOF'\nold = '{G} pull origin'\nEOF", "pass"),
    ("double-quoted heredoc", f'python3 - <<"EOF"\nold = "{G} merge x"\nEOF', "pass"),
    ("heredoc to bash", f"bash <<'EOF'\n{G} commit -m x\nEOF", "BLOCK"),
    ("heredoc piped to sh", f"cat <<'EOF' | sh\n{G} commit -m x\nEOF", "BLOCK"),
    ("unquoted heredoc", f"python3 - <<EOF\n$({G} commit -m x)\nEOF", "BLOCK"),
    ("commit after heredoc", f"cat <<'EOF' > f\n{G} pull\nEOF\n{G} commit -m x", "BLOCK"),
    ("unclosed heredoc", f"cat <<'EOF'\n{G} commit -m x", "BLOCK"),
    ("worktree add", f"{G} worktree add -b x ../wt origin/develop", "pass"),
    ("-C worktree add", f"{G} -C /repo worktree add -b x ../wt origin/develop", "pass"),
    ("-c worktree add", f"{G} -c core.x=y worktree add ../wt", "pass"),
    ("-C stash list", f"{G} -C /repo stash list", "pass"),
    ("-C commit", f"{G} -C /repo commit -m x", "BLOCK"),
    ("-C worktree then commit", f"{G} -C /r worktree add ../wt && {G} -C /r commit -m x", "BLOCK"),
    ("PR title", f'gh pr create --title "fix: keep personal {G} config out" --body-file b.md', "pass"),
    ("single-quoted text", f"echo 'run {G} commit later' > notes.md", "pass"),
    ("apostrophe in title", f'gh pr create --title "don\'t {G} merge" --label bug', "pass"),
    ("shell name in title", f'gh pr create --title "bash {G} config"', "pass"),
    ("search text", f'grep -rn "{G} push" docs', "pass"),
    ("log search", f'{G} log --grep "revert the {G} add"', "pass"),
    ("comment", f"# stand-in {G} config\nls", "pass"),
    ("comment after command", f"ls # then {G} commit", "pass"),
    ("apostrophe in comment", f"# don't\n{G} commit -m 'x y'", "BLOCK"),
    ("title then commit", f'echo "a b" && {G} commit -m "c d"', "BLOCK"),
    ("substitution in quotes", f'echo "sha is $({G} commit -m x)"', "BLOCK"),
    ("backticks in quotes", f'echo "sha is `{G} commit -m x`"', "BLOCK"),
    ("quotes in substitution", f'echo "x $(echo "a" ; {G} commit -m "b c") y"', "BLOCK"),
    ("data in substitution", f'echo "x $(echo "a {G} commit b") y"', "pass"),
    ("escaped quote", f'echo "a \\" b" ; {G} commit -m "c d"', "BLOCK"),
    ("ANSI-C quote", f"echo $'a \\' b' ; {G} commit -m 'c d'", "BLOCK"),
    ("hash inside a word", f"echo a#b ; {G} commit -m x", "BLOCK"),
    ("bash -c", f'bash -c "{G} commit -m x"', "BLOCK"),
    ("/bin/bash -c", f'/bin/bash -c "{G} commit -m x"', "BLOCK"),
    ("eval", f'eval "{G} commit -m x"', "BLOCK"),
    ("piped to sh", f'echo "{G} commit -m x" | sh', "BLOCK"),
    ("python -c", f"python3 -c 'import os; os.system(\"{G} commit -m x\")'", "BLOCK"),
    ("perl -e", f"perl -e 'system(\"{G} commit -m x\")'", "BLOCK"),
    ("alias", f"{G} -c alias.z='!{G} commit -m x' z", "BLOCK"),
    ("ssh", f'ssh host "cd repo && {G} pull"', "BLOCK"),
    ("xargs", f"ls | xargs -I_ {G} add _", "BLOCK"),
    ("quoted path with space", f'{G} -C "/my repo" commit -m x', "BLOCK"),
    ("subshell", f'(cd "a b" && {G} add .)', "BLOCK"),
    ("unquoted heredoc apostrophe", f"cat <<EOF\ndon't\nEOF\n{G} commit -m 'x'", "BLOCK"),
    ("case in substitution", f'echo "$(case x in x) {G} add . ;; esac)"', "BLOCK"),
    ("unclosed quote", f'echo "a b ; {G} commit -m x', "BLOCK"),
    ("command in a variable", f'X="{G} commit -m x"; $X', "BLOCK"),
    ("command in single quotes", f"X='{G} commit -m x'; $X", "BLOCK"),
    ("git in a variable", f'G="{G} -C /repo"; $G commit -m x', "BLOCK"),
    ("git in a variable, bare", f"G={G}; $G add .", "BLOCK"),
    ("git in a variable, by its path", f"G=/usr/bin/{G}; $G add .", "BLOCK"),
    ("git and options in a variable, by its path", f"G='/usr/bin/{G} -C /repo'; $G add .", "BLOCK"),
    ("git in an exported variable, in braces", f'export G="{G} -C /repo"\n"${{G}}" stash', "BLOCK"),
    ("git in an array", f'G=({G} -C /repo); "${{G[@]}}" checkout -- f', "BLOCK"),
    ("git in a variable, with a quoted path", f"G=\"{G} -C '/my repo'\"; $G reset --hard", "BLOCK"),
    ("git in a variable, in a substitution", f'G="{G} -C /repo"; echo "$($G commit -m x)"', "BLOCK"),
    ("read-only use of git in a variable", f'G="{G} -c commit.gpgsign=false"; $G log -1; $G diff -- config', "pass"),
    ("git in a variable, with other uses", f'G="{G} -C /repo"; $G status; echo "$G commit"; echo $GX add', "pass"),
    ("scratch repo in a variable", f'G="{G} -C {{tmp}}/scratch"; $G commit -m x', "pass"),
    ("variable set to a scratch repo and to a real one", f'G="{G} -C /repo"; $G add .; G="{G} -C {{tmp}}/scratch"', "BLOCK"),
    ("checkout-index", f"{G} checkout-index -a -f", "BLOCK"),
    ("repack", f"{G} repack -a -d", "BLOCK"),
    ("maintenance", f"{G} maintenance run", "BLOCK"),
    ("replace a commit", f"{G} replace a b", "BLOCK"),
    ("replace list", f"{G} replace; {G} replace -l 'v*'; {G} replace --list", "pass"),
    ("scratch repo, then a real one after an option", f"{G} -C {{tmp}}/scratch -c x=y -C /repo reset --hard", "BLOCK"),
    ("scratch repo, then a real one after a flag", f"{G} -C {{tmp}}/scratch --no-pager -C /repo reset --hard", "BLOCK"),
    ("scratch repo, then a real one directly", f"{G} -C {{tmp}}/scratch -C /repo reset --hard", "BLOCK"),
    ("two scratch commands", f"{G} -C {{tmp}}/scratch add . && {G} -C {{tmp}}/scratch commit -m x", "pass"),
    ("worktree add that moves a branch", f"{G} worktree add -B main ../w HEAD~3", "BLOCK"),
    ("worktree add that moves a branch, after the path", f"{G} -C /repo worktree add ../w HEAD~3 -fB main", "BLOCK"),
    ("quoted verb", f'{G} "reset" --hard', "BLOCK"),
    ("single-quoted verb", f"{G} 'commit' -m x", "BLOCK"),
    ("quoted git", f"'{G}' commit -m x", "BLOCK"),
    ("quoted refspec", f'{G} fetch origin "HEAD:main"', "BLOCK"),
    ("search piped to awk", f"grep -rn '{G} commit' docs | awk -F: '{{print $1}}' | sort | sed 's/a/b/'", "pass"),
    ("search piped to awk that splits on a pipe", f"grep -rn '{G} commit' docs | awk -F'|' '$1 || $2 {{print $1}}'", "pass"),
    ("search piped to xargs echo", f"grep -rln '{G} commit' docs | xargs -0 -n 1 echo", "pass"),
    ("awk that calls system", f"echo '{G} commit -m x' | awk '{{system($0)}}'", "BLOCK"),
    ("awk that pipes to a shell", f"echo '{G} commit -m x' | awk '{{print | \"sh\"}}'", "BLOCK"),
    ("awk with its own command", f"awk 'BEGIN {{system(\"{G} commit -m x\")}}'", "BLOCK"),
    ("awk with a double-quoted program", f'echo \'{G} commit -m x\' | awk "{{print | \\"sh\\"}}"', "BLOCK"),
    ("text piped to xargs env", f"echo '{G} commit -m x' | xargs env", "BLOCK"),
    ("text piped to a bare xargs shell", f"echo '{G} commit -m x' | xargs -I {{}} sh -c {{}}", "BLOCK"),
    ("new branch and new tag", f"{G} branch new HEAD~1; {G} tag -a v1 -m x", "pass"),
    ("awk program in a heredoc", f"awk -f - <<'EOF'\nBEGIN {{ system(\"{G} commit -m x\") }}\nEOF", "BLOCK"),
    ("awk program in a file", f"echo 'BEGIN {{ system(\"{G} reset --hard\") }}' > p.awk; awk -f p.awk", "BLOCK"),
    ("awk program in a variable", f'P=\'BEGIN {{ system("{G} reset --hard") }}\'; awk "$P"', "BLOCK"),
    ("text piped to an awk program file", f"echo '{G} commit -m x' | awk -f run.awk", "BLOCK"),
    ("awk before a search with a pipe in it", f"awk '{{print $1}}' log.txt | grep -E '{G} commit|{G} push'", "pass"),
    ("search piped to awk with a variable", f"grep -rn '{G} commit' docs | awk -v n=\"$N\" -F ':' '{{print n, $1}}'", "pass"),
    ("temp repo, verb with its own -C", f"{G} -C /tmp/r switch -C topic && {G} -C /tmp/r commit -C HEAD", "pass"),
    ("quoted argument named after a verb", f"{G} branch --list \"add\"; {G} tag -l 'merge'", "pass"),
    ("quoted verb of a subcommand", f"{G} submodule 'add' x", "BLOCK"),
    ("quoted option", f"{G} branch '-f' main HEAD~3", "BLOCK"),
    ("quoted verb after an option", f"{G} -C /repo 'reset' --hard", "BLOCK"),
    ("xargs option whose value is a safe program", f"echo '{G} commit -m x' | xargs -E echo env", "BLOCK"),
    ("xargs flags, then an option whose value is a safe program", f"echo '{G} commit -m x' | xargs -0E echo env", "BLOCK"),
    ("text in a variable", f'T="keep {G} config out"; echo "$T"', "pass"),
    ("fetch a PR ref", f"{G} fetch origin pull/1/head", "pass"),
    ("fetch a PR ref, then worktree", f"{G} fetch origin pull/1/head && {G} worktree add --detach ../wt abc123", "pass"),
    ("fetch a PR ref, then commit", f"{G} fetch origin pull/1/head && {G} commit -m x", "BLOCK"),
    ("pull a PR ref", f"{G} pull origin pull/1/head", "BLOCK"),
    ("checkout a PR ref", f"{G} checkout pull/1/head", "BLOCK"),
    ("temp repo commit", f'{G} -C /tmp/r commit -m "a b"', "pass"),
    ("writebaseline", "basedpyright --writebaseline", "BASELINE"),
    ("commit in a long command", f"{G} commit -m x\n" + "echo a\n" * 200_000, "BLOCK"),
    ("writebaseline in a long command", "basedpyright --writebaseline\n" + "echo a\n" * 200_000, "BASELINE"),
    ("harmless long command", "echo a\n" * 200_000, "pass"),
    ("writebaseline in a longer word", "tool --writebaselines", "pass"),
    ("branch force", f"{G} branch -f main HEAD~3", "BLOCK"),
    ("branch force after the name", f"{G} branch main HEAD~3 --force", "BLOCK"),
    ("branch copy", f"{G} branch -C a b", "BLOCK"),
    ("branch delete remote", f"{G} branch -rd origin/x", "BLOCK"),
    ("branch upstream", f"{G} branch --set-upstream-to=origin/x", "pass"),
    ("branch upstream, short option", f"{G} branch -u origin/x", "pass"),
    ("branch list", f"{G} branch -avv --sort=-committerdate --format='%(refname)'", "pass"),
    ("branch list with a nested git", f"{G} branch -a --contains $({G} -C /repo rev-parse HEAD)", "pass"),
    ("nested branch force", f"echo $({G} branch -f main HEAD~3)", "BLOCK"),
    ("file named after a verb", f"{G} ls-files config.toml", "pass"),
    ("help for a verb", f"{G} help add", "pass"),
    ("branch show-current", f"{G} branch --show-current", "pass"),
    ("tag force", f"{G} tag -f v1", "BLOCK"),
    ("tag delete", f"{G} tag --delete v1", "BLOCK"),
    ("tag list", f"{G} tag -l 'v*' --sort=-creatordate", "pass"),
    ("update-index", f"{G} update-index --assume-unchanged f", "BLOCK"),
    ("read-tree", f"{G} read-tree HEAD", "BLOCK"),
    ("symbolic-ref write", f"{G} symbolic-ref HEAD refs/heads/x", "BLOCK"),
    ("symbolic-ref delete", f"{G} symbolic-ref -d refs/heads/x", "BLOCK"),
    ("symbolic-ref read", f"{G} symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null", "pass"),
    ("remote set-url", f"{G} remote set-url origin x", "pass"),
    ("remote add", f"{G} remote add up x", "pass"),
    ("remote add, then commit", f"{G} remote add up x && {G} commit -m x", "BLOCK"),
    ("submodule sync", f"{G} submodule sync", "pass"),
    ("submodule add writes the index", f"{G} submodule add x", "BLOCK"),
    ("remote list", f"{G} remote -v", "pass"),
    ("sparse-checkout set", f"{G} sparse-checkout set a", "BLOCK"),
    ("sparse-checkout list", f"{G} sparse-checkout list", "pass"),
    ("prune", f"{G} prune --expire=now", "BLOCK"),
    ("fetch with prune", f"{G} fetch --prune origin", "pass"),
    ("fetch into a branch", f"{G} fetch . HEAD:main", "BLOCK"),
    ("forced fetch into a branch", f"{G} fetch -f origin x:main", "BLOCK"),
    ("fetch into a tracking ref", f"{G} fetch origin +refs/heads/x:refs/remotes/origin/x", "pass"),
    ("fetch from an scp URL", f"{G} fetch --depth 1 git@github.com:o/r.git main", "pass"),
    ("fetch from an https URL", f"{G} fetch https://github.com/o/r.git main", "pass"),
    ("git by its path", f"/usr/bin/{G} commit -m x", "BLOCK"),
    ("read-only git by its path", f"/usr/bin/{G} worktree add ../wt", "pass"),
    ("continued line", f"{G} -C /repo \\\n  push", "BLOCK"),
    ("continued line after git", f"{G} \\\n  commit -m x", "BLOCK"),
    ("comment that ends in a backslash", f"# note \\\n{G} commit -m x", "BLOCK"),
    ("continued read-only line", f"{G} log \\\n  --oneline", "pass"),
    ("heredoc to bash by its path", f"/bin/bash <<'EOF'\n{G} commit -m x\nEOF", "BLOCK"),
    ("heredoc to ssh", f"ssh host <<'EOF'\n{G} pull\nEOF", "BLOCK"),
    ("heredoc to a .sh file", f"cat <<'EOF' > run.sh\n{G} pull\nEOF", "pass"),
    ("submodule foreach", f'{G} submodule foreach "{G} reset --hard"', "BLOCK"),
    ("node --eval", f"node --eval \"require('child_process').execSync('{G} commit -m x')\"", "BLOCK"),
    ("apply --stat --apply --index", f"{G} apply --stat --apply --index p", "BLOCK"),
    ("apply --check --index", f"{G} apply --check --index p", "pass"),
    ("-C apply", f"{G} -C /repo apply fix.patch", "pass"),
    ("-C apply --index", f"{G} -C /repo apply --index fix.patch", "BLOCK"),
    ("apply, then an option on the next line", f"{G} apply fix.patch\ngrep -N x f", "pass"),
    ("global config list", f"{G} config --global --list", "pass"),
    ("read-only form before a semicolon", f"{{ {G} stash list; }} | shasum", "pass"),
    ("read-only form in a substitution", f"echo $({G} config --list)", "pass"),
    ("read-only form, then a denied one", f"{G} stash list; {G} stash", "BLOCK"),
    ("config origin", f"{G} config --show-origin --get user.name", "pass"),
    ("global config write", f"{G} config --global user.name x", "BLOCK"),
    ("config read by key", f"{G} config user.name", "pass"),
    ("config read by key, in a chain", f"{G} config user.name 2>/dev/null; {G} -C /repo config --global user.email | cat", "pass"),
    ("config read by key, in a substitution", f'echo "$({G} config branch.main.remote)"', "pass"),
    ("typed config read", f"{G} config --type=bool --get core.bare && {G} config --bool core.bare", "pass"),
    ("config write", f"{G} config user.name Rob", "BLOCK"),
    ("config write of a quoted value", f"{G} config user.name 'Rob Gant'", "BLOCK"),
    ("config write of an empty value", f"{G} config user.name ''", "BLOCK"),
    ("config write of a substitution", f"{G} config user.name $(whoami)", "BLOCK"),
    ("config write after a redirect", f"{G} config user.name 2>/dev/null Rob", "BLOCK"),
    ("config write after a joined redirect", f"{G} config user.name &>/dev/null Rob", "BLOCK"),
    ("config write on a continued line", f"{G} config user.name \\\n  Rob", "BLOCK"),
    ("config write through xargs", f"echo Rob | xargs {G} config user.name", "BLOCK"),
    ("typed config write", f"{G} config --type=bool core.bare true", "BLOCK"),
    ("config unset", f"{G} config --unset user.name", "BLOCK"),
    ("path named after a verb", f"{G} diff -- config", "pass"),
    ("search word named after a verb", f"{G} -C /repo log --grep merge", "pass"),
    ("path named after a verb, then a denied command", f"{G} diff -- config && {G} checkout -- config", "BLOCK"),
    ("denied command in a read-only one", f"{G} show $({G} stash create; {G} stash)", "BLOCK"),
    ("read-only command, then a pipe to a denied one", f"{G} diff | {G} apply --index", "BLOCK"),
    ("text after a script run", f"bash x.sh; echo 'please {G} commit now'", "pass"),
    ("text before a script run", f"echo 'please {G} commit now' && bash x.sh", "pass"),
    ("search after xargs", f"ls | xargs wc -l\ngrep 'run {G} checkout x' f", "pass"),
    ("search with a joined redirect after a script run", f"bash x.sh; grep 'run {G} checkout x' f 2>&1", "pass"),
    ("text piped to a shell after another command", f"ls; echo '{G} commit -m x' | bash", "BLOCK"),
    ("text piped to a shell on the next line", f"echo '{G} commit -m x' |\n  bash", "BLOCK"),
    ("text piped to a shell after a comment", f"echo '{G} commit -m x' | # run it\n  bash", "BLOCK"),
    ("text and errors piped to a shell", f"echo '{G} commit -m x' 2>&1 |& bash", "BLOCK"),
    ("text in a variable that a shell runs", f'c="cd x && {G} commit -m x"; bash -c "$c"', "BLOCK"),
    ("text in an array that a shell runs", f'c=("cd x && {G} commit"); bash -c "$c"', "BLOCK"),
    ("text in a file that a shell runs", f"echo '{G} commit -m x' > f.sh; bash f.sh", "BLOCK"),
    ("text in a tee file that a shell runs", f"echo '{G} commit -m x' | tee f.sh; bash f.sh", "BLOCK"),
    ("text in a loop that a shell runs", f"for c in '{G} commit -m x'; do bash -c \"$c\"; done", "BLOCK"),
    ("text in a group that a shell runs", f"{{ echo '{G} commit -m x'; echo ls; }} | bash", "BLOCK"),
    ("text in a subshell that a shell runs", f"(echo '{G} commit -m x'; echo ls) | bash", "BLOCK"),
    ("text in a function argument that a shell runs", f"f() {{ bash -c \"$1\"; }}; f '{G} commit -m x'", "BLOCK"),
    ("text in a positional parameter that a shell runs", f"set -- '{G} commit -m x'; bash -c \"$1\"", "BLOCK"),
    ("text in the last argument that a shell runs", f"echo '{G} commit -m x'; bash -c \"$_\"", "BLOCK"),
    ("quoted text in a heredoc to a shell", f"bash <<'EOF'\nls; eval \"\n{G} commit -m x\"\nEOF", "BLOCK"),
    ("scratch repo", f"{G} -C {{tmp}}/scratch reset --hard", "pass"),
    ("folder in a scratch repo", f"{G} -C {{tmp}}/scratch/sub reset --hard", "pass"),
    ("push from a scratch repo", f"{G} -C {{tmp}}/scratch push", "BLOCK"),
    ("linked worktree in a temp folder", f"{G} -C {{tmp}}/linked reset --hard HEAD~3", "BLOCK"),
    ("folder in a linked worktree", f"{G} -C {{tmp}}/linked/sub stash clear", "BLOCK"),
    ("link to a folder outside temp", f"{G} -C {{tmp}}/link reset --hard", "BLOCK"),
    ("new worktree in a temp folder", f"{G} worktree add /tmp/new-wt x && {G} -C /tmp/new-wt reset --hard", "BLOCK"),
]


def make_repos(tmp: Path) -> None:
    """Make the folders that the `{tmp}` cases name. The hook reads only the kind of `.git`."""
    (tmp / "scratch" / ".git").mkdir(parents=True)
    (tmp / "scratch" / "sub").mkdir()
    (tmp / "linked" / "sub").mkdir(parents=True)
    (tmp / "linked" / ".git").write_text("gitdir: /repo/.git/worktrees/linked\n", encoding="utf-8")
    (tmp / "link").symlink_to(Path.home())


def broken_hook_failures(plugin_root: Path) -> list[str]:
    """The guard must block when its input is not JSON, when the match is slow, and when the machine has no uv."""
    slow = f"{G} log -- " + f"{G} " * 100_000
    runs = {
        "input that is not JSON": run_hook(plugin_root, "not json"),
        "slow match": run_hook(plugin_root, json.dumps({"tool_input": {"command": slow}})),
        "no uv": run_hook(plugin_root, json.dumps({"tool_input": {"command": "ls"}}), PATH="/nonexistent"),
    }
    return [f"{name}: expected exit 2, got {done.returncode}" for name, done in runs.items() if done.returncode != 2]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        plugin_root = tmp / "plugin root"
        shutil.copytree(ROOT, plugin_root, ignore=shutil.ignore_patterns("__pycache__"))
        make_repos(tmp)
        commands = [command.replace("{tmp}", folder) for _, command, _ in CASES]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda command: run(plugin_root, command), commands))
        failures = [
            f"{name}: expected {expected}, got {got}" for (name, _, expected), got in zip(CASES, results, strict=True) if got != expected
        ]
        failures += broken_hook_failures(plugin_root)
    for failure in failures:
        print(f"FAIL {failure}")
    if failures:
        sys.exit(1)
    print("ALL PASS")


if __name__ == "__main__":
    main()
