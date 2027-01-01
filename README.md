# claude-plugins

Rob Gant's Claude Code plugins, shared as the `rgant` plugin marketplace.
Install only the plugins you want. Each plugin works on its own.

## Plugins

- [writing](plugins/writing/) holds the writing standards: ASD-STE100 Simplified
  Technical English for procedures, and a guide for explanations. It also holds
  the skills that apply them, and hooks that check prose as Claude writes it.
- [coding](plugins/coding/) holds the rules for code and for tests. A hook loads
  them in each session.
- [reviews](plugins/reviews/) holds the checks that every code review makes, for
  living docs, reuse, and input validation. A hook loads its guide in each
  session. It also gets second-opinion code reviews from other models. See
  [gemini-review](plugins/reviews/skills/gemini-review/README.md) and
  [codex-review](plugins/reviews/skills/codex-review/README.md). A ledger
  records what each review pass finds. Gemini stays off until you set
  `REVIEWS_GEMINI=on`. Codex runs only when you ask for it, and the ledger does
  not record its findings.
- [statusline](plugins/statusline/) is a status line with the folder, git state,
  model, context use, and session tokens. Run `/statusline:setup` after you
  install it.
- [debugging](plugins/debugging/) holds a debugging method that tests each
  hypothesis against gathered facts. A hook loads its core guide in each
  session, and a second hook restates the table rule on each prompt.
- [delegation](plugins/delegation/) holds the rules for when Claude gives work
  to a fork or to a fresh subagent. A hook loads its core guide in each session.
- [advisor](plugins/advisor/) holds a read-only reviewer that runs on Fable. A
  hook gives it your recent messages, so it can check a plan against what you
  asked for.
- [git-guard](plugins/git-guard/) keeps Claude from changing git state, so you
  stage, commit, and push yourself. A hook blocks each such Bash command.
- [accessibility](plugins/accessibility/) holds a short accessibility guide. A
  hook loads it when Claude first works on a UI file. If the project lacks an
  accessibility linter or an axe scan, Claude suggests one.

A plugin skill runs as `/<plugin>:<skill>`, for example `/writing:prose-gate`.

## Install

Every plugin except `statusline` runs its Python scripts through
[uv](https://docs.astral.sh/uv/), with Python 3.14 or later. Install uv first.
Then run `uv python install 3.14` before your first session. A hook has a short
timeout, and a download can take longer. The `statusline` plugin needs `jq`.

A Gemini review from the `reviews` plugin needs `jq` and the agy (Antigravity)
CLI, signed in to a Google account. A Gemini review runs inside the repository
and sends code to Google. It can send any file that it reads, even one that
`.gitignore` excludes. It also sends the review standards and the review guide.
[Setup on a new machine](plugins/reviews/skills/gemini-review/README.md#setup-on-a-new-machine)
gives the steps.

A Codex review from the `reviews` plugin needs `jq` and the
[Codex](https://github.com/openai/codex) CLI. It also needs a file that maps
each repo to a ChatGPT account. It sends code to OpenAI, with the same reach as
a Gemini review.
[Setup on a new machine](plugins/reviews/skills/codex-review/README.md#setup-on-a-new-machine)
gives the steps.

Install one plugin in one step, on Claude Code 2.1.275 or later:

- `/plugin install writing --marketplace rgant/claude-plugins`

Or add the marketplace, then install each plugin you want:

- `claude plugin marketplace add rgant/claude-plugins`
- `claude plugin install writing@rgant`

To work on the plugins, add a local clone as the marketplace:

```sh
claude plugin marketplace add ~/Programming/claude-plugins
```

A local-path marketplace reads the files live from the clone. An edit takes
effect at the next session start, or after `/reload-plugins` in a session
([plugin marketplaces](https://code.claude.com/docs/en/plugin-marketplaces.md)).

## Feedback

To report a problem or to suggest a change, open an issue with the
[feedback form](https://github.com/rgant/claude-plugins/issues/new?template=feedback.yml).
The repository is public, so remove client names and private text from each
example.

The `writing` plugin can also learn from your own edits to Claude's drafts. That
feedback loop is off by default.
[Learning from edits](plugins/writing/README.md#learning-from-edits) tells you
how to turn it on.

## Rob's CLAUDE.md

A plugin cannot load a `CLAUDE.md`. Rob's shared rules are in
[claude-md/](claude-md/README.md), to copy or to import.

## Session audit

[tools/audit_sessions.py](tools/audit_sessions.py) counts, for each month, how
the sessions follow the guides of the `writing`, `coding`, `debugging`,
`delegation`, `reviews`, `accessibility`, and `advisor` plugins. It reads the
transcripts in `~/.claude/projects`, and it appends counts, with no transcript
text, to `~/.claude/session-audit/totals.jsonl`. Run it by its path. Add
`--sessions` to list each flagged session, newest first, as the check name, the
start date, and the session ID. To compare the sessions before and after a guide
change, add `--split YYYY-MM-DD` with the date of the change. A record from
before the audit kept dates has only a month, so a split inside that month puts
it in its own row. To give each model its own row, add `--by-model`. A guide
that helps one model can be useless to the next one.

The audit also counts what the `git-guard` hook does:

- `blocked`: the git commands that the hook blocked, with a count for each verb.
  If one verb has many blocks, read some of them, because its rule can be too
  strict.
- `repeat`: a denied command that Claude sent after a block and before you
  replied. Claude must stop there and tell you.
- `ran`: a command that the hook denies but that ran. If the count is above 0,
  the hook was off, or the session is older than the rule.

`--sessions` lists each session with a `repeat` or a `ran`. No count shows an
undo that Claude did another way after a block, so the plugin audit reads what
Claude did next.

[tools/audit_reminder.py](tools/audit_reminder.py) tells Claude to offer a
plugin audit when the last one is older than its `DUE_AFTER`. The
[auditing-plugins](.claude/skills/auditing-plugins/SKILL.md) skill runs the
audit, reads the flagged sessions, and recommends an action for each plugin. Ask
Claude how your plugins perform, or accept the offer. To set it up on a new
machine, add a `SessionStart` hook to `~/.claude/settings.json` with this
command and a `timeout` of 5:

```sh
uv run --no-project --quiet --python ">=3.14" "$HOME/Programming/claude-plugins/tools/audit_reminder.py"
```

Use the path of your clone.

## Layout

- [.claude-plugin/marketplace.json](.claude-plugin/marketplace.json) lists the
  plugins.
- Each plugin is a folder in `plugins/`. The marketplace entry name and the
  `name` in the plugin's `plugin.json` must be the same.
- Each plugin stands alone. A plugin never adds a hook or context for a concern
  of a different plugin.
- A plugin update replaces the plugin folder. Keep plugin state in
  `${CLAUDE_PLUGIN_DATA}`.
- `tests/` holds checks for the whole repo. Each plugin keeps its own tests in
  its own `tests/` folder.
- `tools/` holds Rob's session audit and its reminder. They serve Rob, so they
  belong to no plugin.
- `pyproject.toml` and `uv.lock` hold the development tools, such as ruff. No
  plugin uses them.

## Checks

CI runs these checks on each push. Run them locally before a pull request:

- `claude plugin validate .`
- `dprint check`
- `uv run --locked ruff check .` and `uv run --locked ruff format --check .`
- `shellcheck` on each `.sh` file, and `actionlint`
- Each `test_*.py` script in `tests/` and in a plugin `tests/` folder, run with
  `uv run --no-project --python ">=3.14"`

[dprint](https://dprint.dev/install/) formats the Markdown, JSON, YAML, and TOML
files. A project hook, `.claude/hooks/format-on-stop.sh`, formats each
uncommitted file when Claude finishes a turn. To format every file, run
`dprint fmt`. To update the plugins that `dprint.jsonc` pins, run
`dprint config update`, because Dependabot does not read that file.

## License

[MIT](LICENSE). A file copied from another project keeps its own attribution.
