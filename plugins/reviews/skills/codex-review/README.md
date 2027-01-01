# codex-review

This is an unofficial community skill. OpenAI does not make or support it.

Claude Code starts a read-only [Codex](https://github.com/openai/codex) review,
then checks each finding against the code before it reports.
[SKILL.md](SKILL.md) holds the steps for Claude.
[scripts/codex-review.sh](scripts/codex-review.sh) runs the review, and `--help`
lists its options.

A second model catches defects that Claude misses. Codex runs only when the user
asks for it. The ledger and the gate in
[second-opinion.md](../../guides/second-opinion.md) do not start it, and the
ledger has no source for its findings.

## The account

A person can have a ChatGPT account for each employer or client, and the code of
a repo must go only to the right one. `~/.config/codex-review/accounts` maps
each owner or repo to a Codex home, which is a folder that holds one login.

```text
github.com/example-org/       ~/.codex-work
github.com/example-org/blog   ~/.codex-personal
```

The script takes the `origin` remote of the repo under review and uses the
longest entry that matches it. It starts no review if one of these is true:

- No entry matches the remote, or the repo has no `origin`.
- Two lines give the matching entry different Codex homes.
- The Codex home is a relative path.
- `config.toml` in the Codex home does not lock the login to ChatGPT and to one
  workspace.
- The Codex home has no login, or Codex keeps the login in a keyring and not in
  `auth.json`.
- The stored login is for a workspace other than the locked one.
- The Codex home has no `AGENTS.md`, because a review without your rules would
  still look complete.

To see which account a repo gets, run the script with `--check-account`. It
starts no review.

The script trusts the `origin` URL and the workspace ID in `config.toml`. If
either one is wrong, the code goes to the wrong account, so compare the
workspace ID with the ID of the right account during setup.

## Decisions

**The remote picks the account, not an environment variable.** A variable
follows the session. If a session starts in one repo and then reviews another,
the variable would send the second repo to the first account.

**No default account.** A default would send a repo that nobody mapped to some
account, and nobody would see it.

**ChatGPT login, not an API key.** The login uses the plan allowance, but an API
key bills per token. The script removes the key variables, so Codex can use only
the login.

**The Codex sandbox limits writes.** The script passes `--sandbox read-only`,
which covers the shell commands that Codex runs. A request in the prompt is not
a limit.

**The target holds only this repo.** The script skips a nested repo, a
submodule, and a link out of the repo, because each one can belong to another
account. The diff ignores `textconv` filters, because a filter can decrypt a
secret.

**Web search stays on.** The reviewer can look up vendor docs, which makes a
finding more accurate. A search query can hold words from the code, and the same
is true of a search by Claude Code.

**High effort by default.** Codex can default to low effort. In one comparison
on the same change, high effort found every defect that the default found, and
more of low severity.

**The rules go into the prompt.** Codex loads `AGENTS.md` but not `CLAUDE.md`,
and it does not follow a Claude `@` import. So the script adds the text of the
repo's `CLAUDE.md` and of the files in `CODEX_REVIEW_STANDARDS` and
`CODEX_REVIEW_GUIDE`.

## Limits

- The sandbox limits what Codex can write, not what it can read. What Codex
  reads goes to OpenAI, and an ignored file such as `.env.local` is no
  exception. The prompt tells Codex not to read a nested repo or a file outside
  the repo, but nothing enforces it.
- The sandbox does not limit an MCP server or a hook in the `config.toml` of the
  Codex home. Do not add either one to a home that you use for reviews.
- With `--base`, Codex reads the files in the working tree. Run the review from
  a clean pull request worktree. If the tree is not clean, the script says so.

## Setup on a new machine

Do these steps for each ChatGPT account:

1. Install Codex: `brew install --cask codex`.
2. Get the ID of the workspace from its settings page in ChatGPT, or from its
   administrator. Do not copy it from a login, because the login can be for the
   wrong account.
3. Create a folder for the account, such as `~/.codex-work`.
4. In that folder, create `config.toml` with these lines:

   ```toml
   forced_login_method = "chatgpt"
   forced_chatgpt_workspace_id = "<workspace ID>"
   ```

5. In that folder, create `AGENTS.md` with your own rules for a reviewer. The
   file can be a link.
6. Log in: `CODEX_HOME=~/.codex-work codex login`.
7. Add a line for each owner or repo to `~/.config/codex-review/accounts`.
8. In each repo, run the script with `--check-account`.

To give Codex the shared standards, clone this repo. Then set these variables in
`env` in `~/.claude/settings.json`, each to a full path in the clone:

- `CODEX_REVIEW_STANDARDS`: `plugins/writing/standards.md`,
  `plugins/coding/guides/coding-core.md`, and `plugins/coding/guides/tests.md`,
  with a colon between two paths. The script also adds
  `guides/writing-for-people.md` from the folder of `standards.md`.
- `CODEX_REVIEW_GUIDE`: `plugins/writing/guides/code-review.md`.
