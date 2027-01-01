# gemini-review

This is an unofficial community skill. Google does not make or support it.

Claude Code starts a read-only Gemini review, then checks each finding against
the code before it reports. [SKILL.md](SKILL.md) holds the steps for Claude.
[scripts/agy-review.sh](scripts/agy-review.sh) runs the review, and `--help`
lists its options.

## Why

A second model catches defects that Claude misses. Past reviews from other tools
had two faults: claims the code did not support, and no knowledge of the repo
rules. This skill fixes both:

- The reviewer gets the repo rules, and it can read the code around the change.
- Claude checks every finding against the real code. A finding the code does not
  support goes to the "rejected" list.

## How it works

1. The script writes the target into a run folder under `$TMPDIR`. For
   `--uncommitted`, the target is the diff against `HEAD` and a list of the
   untracked files. For `--base <ref>`, it is the diff of the commits after the
   merge base of `<ref>` and `HEAD`. Paths after either option limit the target
   to the changes under those paths.
2. It asks agy for the quota that is left, which costs no tokens. If less than
   `--min-quota` percent is left, the script exits 4 and starts no review.
3. It writes the permissions of the run into `settings.json` in the run folder.
   "Decisions" gives the reason for each one.
4. It puts the repo's `CLAUDE.md` into the prompt, because agy loads `AGENTS.md`
   and `GEMINI.md` but not `CLAUDE.md`. The text of each file in
   `AGY_REVIEW_STANDARDS` and `AGY_REVIEW_GUIDE` goes in too. If one of those
   files is absent, the script exits 1 and starts no review. The `writing`
   plugin has a review guide at `plugins/writing/guides/code-review.md` in this
   repo.
5. It runs `agy --sandbox -p` in the repo.
6. It compares the state of the repo before and after the run, and it reports a
   difference and each edit that agy refused.

agy also loads `~/.gemini/config/AGENTS.md`. Keep that file free of rules for an
agent that writes or starts subagents. A link to `plugins/writing/standards.md`
in a clone of this repo is safe.

A review is complete when `review.md` holds findings or a "No findings" line,
and ends with the line "REVIEW COMPLETE". Without both, the script exits 2,
because a reply that stopped early can still read like a review. If the quota
runs out during the review, the script exits 4 and prints the reset time.

## Decisions

**Antigravity CLI, not Gemini CLI.** Gemini CLI stopped serving personal Google
accounts on 2026-06-18. A login now fails with
`IneligibleTierError: This client is no longer supported for Gemini Code Assist for individuals`.
Antigravity CLI (`agy`) is Google's replacement
([gemini-cli issue #28229](https://github.com/google-gemini/gemini-cli/issues/28229)).

**Subscription login, not an API key.** An account login uses the flat-fee plan
allowance. An API key bills per token. The script removes the Google key
variables from the environment, so agy can only use the login.

**The real repo, with writes blocked.** A reviewer that sees only the changed
files cannot follow a change to its callers. agy has no read-only flag, so the
script builds one from the permission settings. Tests on agy 1.6.4 showed these
results:

- A `deny` rule refuses a file edit, and the run goes on. Without a rule, the
  first action that needs an approval ends a headless run with no review. So the
  settings allow or deny each kind of action that a review can use.
- A call to an MCP tool also needs an approval, and it ended a run with an empty
  review. The settings deny MCP calls, because an MCP tool can write outside the
  repo, where the sandbox does not reach. With the `deny` rule, the run goes on.
- The sandbox refuses a write from a shell command in the default agent mode. In
  the auto mode, the same write succeeded. So the settings set the mode, and
  they do not depend on the user's own agy settings.
- The reviewer has no search without the shell, so the shell stays on. The
  sandbox gives a shell command no network.

If a later agy release opens a gap, the comparison of the repo state still shows
a write to a tracked or untracked file, but not to a file that Git ignores, such
as `.env.local`. The script never undoes a change, because an edit by the user
during the run looks the same.

**agy gets the same trust as Claude Code.** The script adds no limit on what agy
loads or reads. agy uses the skills and the hooks in `.agents/` of the repo, and
it starts the MCP servers there, as in a manual run. Claude Code runs the
project hooks in `.claude/` in the same way
([what runs before you trust a folder](https://code.claude.com/docs/en/permissions.md#what-runs-before-you-trust-a-folder)),
and a pull request worktree also runs the author's code in `npm ci` and in the
tests. So a limit on agy alone would cost function and close no gap. This rests
on one condition: the pull request comes from a person you trust. Do not run the
script, Claude Code, or an install on a branch from a stranger.

**Terms of use.** The Antigravity FAQ says: "Wrapping agy inside third-party
coding agents or applications ... is not supported under consumer plans." Rob
reads "wrapping" as building agy into another product. This skill runs the
official `agy` with documented flags, the same as a person at a terminal. A
community reply on the Google AI forum agrees, but no Google staff answered
([forum thread](https://discuss.ai.google.dev/t/clarification-on-codex-claude-skill-invoking-the-official-agy-cli-through-a-local-powershell-wrapper/185949)).
This skill meets the conditions in that reply:

- Send agy a real task.
- Use documented flags only.
- Never bundle agy or credentials.
- Label the skill as unofficial. The top of this README does that.

**When a review calls it.** A user can ask for it, and `REVIEWS_GEMINI` does not
apply to that request. If the user sets `REVIEWS_GEMINI=on`, Gemini also reviews
each pull request that Claude reviews. The gate is off by default, because each
review sends code of the repository to Google.
[second-opinion.md](../../guides/second-opinion.md) holds the steps, and
[review_ledger.py](../../scripts/review_ledger.py) holds the gate.

**The ledger decides whether Gemini stays.** The records from 2026-12-15 to
2026-12-24 show no finding that only Gemini made. Those runs used Gemini 3.7
Flash. On 2026-12-27, Gemini Helium (High) passed each synthetic case in
`plugins/reviews/evals/` in one run. Read
`review_ledger.py report --since 2026-12-28` after a few weeks of reviews. If
Gemini has no unique confirmed finding by then, remove `REVIEWS_GEMINI=on`, and
keep the skill for direct requests.

**Quota.** The settings turn off `useG1Credits`, so a review does not spend paid
credits. `--max-bytes` refuses a large target before agy starts. A lower
`--effort` costs fewer thinking tokens.

## Limits

- The sandbox limits what a shell command can write, not what it can read. What
  the reviewer reads goes to Google, and an ignored file such as `.env.local` is
  no exception.
- With `--base`, the reviewer reads the files in the working tree. Run it from a
  clean pull request worktree. If the tree is not clean, the script says so.
- Each run uses the agy model and effort in
  `~/.gemini/antigravity-cli/settings.json`, unless you give `--model` or
  `--effort`.

## Setup on a new machine

1. Install agy: `brew install --cask antigravity-cli`.
2. Run `agy` once and log in with the Google account.
3. In the Antigravity settings, turn off telemetry and data collection.
4. Give agy the shared standards. Set `AGY_REVIEW_STANDARDS` to the full paths
   of these files in a clone of this repo. Put a colon between two paths.
   - `plugins/writing/standards.md`. The script also adds
     `guides/writing-for-people.md` from the same folder. If
     `~/.gemini/config/AGENTS.md` links to `standards.md`, agy already loads
     that file. In that case, list
     `plugins/writing/guides/writing-for-people.md` instead.
   - `plugins/coding/guides/coding-core.md`
   - `plugins/coding/guides/tests.md`
5. Install this plugin. See the [repo README](../../../../README.md).
