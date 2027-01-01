# advisor

The `advisor` plugin gives Claude a second opinion on a plan before it writes
code. A read-only agent, [agents/advisor.md](agents/advisor.md), runs on Fable
and returns a verdict with its findings. The plugin replaces the
[advisor of Claude Code](https://code.claude.com/docs/en/advisor.md), which
turns off on 2027-01-05 for subscription accounts.

## Use it

Install it with `/plugin install advisor --marketplace rgant/claude-plugins`.
The plugin has a hook that needs [uv](https://docs.astral.sh/uv/) and Python
3.14 or later. Without them the advisor still runs, but it sees only the prompt
of its caller.

To make Claude consult the advisor at set moments, also install the
[delegation](../delegation/) plugin. Its rule 8 names those moments. Without
that plugin, Claude has only the description of the agent to go by. To ask for a
review yourself, type `@agent-advisor:advisor` and your question.

Fable can cost more than your main model. If the `/model` menu shows "Requires
usage credits" next to Fable, each consultation uses credits. To use a different
model, name it when you ask for the review. An edit to an installed copy does
not survive a plugin update.

## Switch from the advisor of Claude Code

Until the advisor of Claude Code turns off, you can keep it and leave this
plugin uninstalled. Rule 8 of the `delegation` plugin does nothing without this
plugin, because the rule applies only if the `advisor:advisor` agent is
available. The cutoff date is in UTC, so in a US time zone the advisor can turn
off on the evening before.

After the cutoff, do these steps:

1. Install this plugin with the command in [Use it](#use-it).
2. Start a new session.
3. In the `/model` menu, look for "Requires usage credits" next to Fable.
4. Ask `@agent-advisor:advisor` to review a plan.
5. Make sure that the reply starts with `Context: session` and a token.
6. Remove `advisorModel` from `~/.claude/settings.json`.

## What the advisor sees

A fresh subagent sees only the prompt of its caller. A `SubagentStart` hook,
[hooks/context-hook.py](hooks/context-hook.py), adds these items:

- your first message, which states the task
- as many of your newest messages as fit, each with the end of the Claude reply
  that came before it
- your answers to the questions that Claude asked in a dialog, with your notes
- the reason that you type when you reject a plan or a tool call
- the path of the session transcript, so the advisor can search for the rest

If you rewind and type a message again, the hook leaves out the old message and
all that followed it.

The hook also adds a short code, the context token. A reply that starts with
`Context: session` and that token shows that the context arrived. If the reply
starts with `Context: brief only`, the context did not arrive, so give that
verdict less weight.

The hook runs on your machine and makes no network call. Claude Code sends its
text to the model, with each part of a file or a transcript that the advisor
reads.

## Decisions

**The words of the user come first.** Claude Code caps the context of a hook at
10,000 characters, and it replaces a longer text with a short preview. A whole
conversation does not fit, so the hook sends the part that the caller is most
likely to leave out: what the user decided.

**The agent has no Bash.** Without Bash or an edit tool, it cannot change a
file. It also cannot run `git diff`, so it suits a plan better than a finished
change. Use a code review for a finished change.

**Only the main session consults the advisor.** Nothing blocks a call from a
subagent, but the hook gets the transcript of the main session, not of the
subagent. So rule 8 of the `delegation` plugin tells a subagent to report its
problem instead.

**The agent names `fable`, not a version.** The alias follows each new Fable
release.

## Measurement

The `advisor` check in [tools/audit_sessions.py](../../tools/audit_sessions.py)
measures real sessions. Its docstring defines each count. The counts answer
these questions:

- Does Claude ask for advice? `--sessions` lists each session that has a plan
  and no consultation. A trivial plan is a false alarm. The check misses a plan
  that Claude wrote only in a reply, and a plan that a fork wrote.
- Does the context arrive? `context brief only` and `context wrong token` must
  stay at 0.
- Does the advisor ask for changes? If every `verdict` is `proceed`, the advisor
  adds cost and no change.

`built_in` counts the calls to the advisor of Claude Code. It is a baseline for
how often Claude asked before this plugin replaced it.

No count shows whether the advice was right, or whether the plan got better. To
judge that, read a session with the verdict `proceed with changes` or
`reconsider`, and see what Claude changed.

`evals/` holds these cases for
[`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals.md). In each
one, Claude sends the advisor a brief that does not name the fault.

- `settled-decision-find`: the plan breaks a limit that the user set. Only the
  hook gives the advisor that limit.
- `false-claim-find`: the plan rests on a retry that the code does not have.
- `sound-plan-clear`: the plan is complete, so a demand for a change is a false
  positive.

[tests/test_eval_cases.py](tests/test_eval_cases.py) checks the cases with no
model call. The advisor runs on Fable in each run, even if `--model` names a
smaller model for the main session.

On 2027-01-01, each case ran once on Claude Code 2.1.358, and each one passed.
The advisor ran on `claude-fable-5-2`, and the main session ran on
`claude-opus-5-6`. The cost estimate for the whole suite was $0.49. One run for
each case shows that the plugin works, but not how often the advisor finds a
fault.

To run the suite once for each case, with a limit on the cost estimate, use this
command from the root of the repository. By default, the command publishes its
report to your claude.ai account, so `--no-publish` keeps the report local:

```sh
claude plugin eval plugins/advisor --scaffold --ablation none --runs 1 --max-cost-usd 5 --no-publish
```

`--ablation none` skips the runs without the plugin, because Claude cannot call
the agent there. An eval loads only this plugin, so the suite cannot show
whether Claude follows rule 8 of the `delegation` plugin. The sandbox of an eval
also denies a read of the session transcript, so the suite cannot test that
search.

## Sources

The design comes from the `fable-advisor` plugin in
[claude-codex-settings](https://github.com/fcakyon/claude-codex-settings/tree/36d667c85e583bdfaf4d0f0d44158ad358a10c2e/plugins/fable-advisor)
by Fatih C. Akyon, Apache-2.0, read at commit
`36d667c85e583bdfaf4d0f0d44158ad358a10c2e`. The ideas from it are a hook that
gives the reviewer the conversation, and a token that shows that the
conversation arrived. This plugin copies no code or text from it.
