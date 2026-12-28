# git-guard

The `git-guard` plugin keeps Claude from losing your work through git. An undo
such as `git checkout` also discards unrelated work in the same files, so Claude
must stop and tell you about a mistake before it undoes one. It is for a person
who reviews each change, curates the index, and signs each commit. If you want
Claude to commit or push for you, do not install it.

A `PreToolUse` hook,
[hooks/block-unsafe-commands.py](hooks/block-unsafe-commands.py), reads each
Bash command before it runs. If the command matches the deny pattern, the hook
blocks it and tells Claude to ask you. The message also tells Claude not to
reach the same undo another way, such as an edit by hand. If Claude broke a file
on purpose to test it, Claude can restore the file from its own copy.

## Use it

Install it with `/plugin install git-guard --marketplace rgant/claude-plugins`.
The hook needs [uv](https://docs.astral.sh/uv/) and Python 3.14 or later. Run
`uv python install 3.14` before your first session. If the hook cannot run, it
blocks every Bash command, because a guard that fails without a sign protects
nothing. The exception is a first run that downloads Python: if the download
passes the hook timeout, Claude Code runs the command.

## What it blocks

- A git command that changes the index, the working tree, or the config, such as
  `git add`, `git checkout`, or `git config user.name Rob`.
- A git command that makes or publishes a commit, such as `git commit` or
  `git push`.
- A git command that moves or deletes a branch or a tag, such as `git branch -f`
  or `git worktree add -B`.
- A git command that destroys a recovery path, such as `git gc` or
  `git reflog expire`.
- `--writebaseline`, an option of the type checker
  [basedpyright](https://docs.basedpyright.com/). It records every current type
  error in a baseline file, and later runs do not report those errors. This rule
  is not about git. It keeps Claude from hiding a type error instead of fixing
  it.

## What it allows

- A read-only git command.
- `git fetch`, unless a refspec such as `HEAD:main` writes to a local branch or
  a tag.
- A new branch with `git branch` or a new tag with `git tag`, because neither
  one loses work. `git checkout -b` and `git switch -c` are blocked, because
  they also change `HEAD`.
- `git worktree`, unless `add -B` can move a branch, because a worktree is a
  separate checkout.
- `git remote`, `git submodule sync`, and a change to the upstream of a branch,
  because no local work depends on them.
- `git apply` with no option that writes the index, because it then changes only
  files, as an editor does.
- Any git verb but `push` in a repository under a temp folder, if the command
  names that folder with `git -C`. A linked worktree does not count, because it
  shares its branches, stash, and config with the main repository.

## Limits

The hook compares text with a pattern, so it stops a mistake, not an attack. A
script that calls git inside itself passes, because the hook sees only the
command that starts the script. If one command sets a variable to a git command
and then uses it, as in `G="git -C /repo"; $G commit`, the hook sees the verb.
It does not see a git command in a shell function, in a variable built from
other variables, or in a variable that a loaded file sets. The hook also does
not see lost work outside git, such as an `rm`, a `>` redirect, or an edit.

No hook can enforce the message. After a block, Claude can still undo its change
with an edit, and the hook does not see it.

The pattern can also block a harmless command, because it finds a verb anywhere
after `git`, except after a read-only verb such as `git log`. In
`git branch --list add`, `add` is a branch, but the hook reads it as the verb.
If the hook blocks a harmless command, add the command to the cases in
[tests/test_block_unsafe_commands.py](tests/test_block_unsafe_commands.py), then
correct the pattern.
