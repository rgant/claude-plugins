# coding

The `coding` plugin holds Rob's rules for code and for tests.

- [guides/coding-core.md](guides/coding-core.md) holds the design principles and
  the code rules.
- [guides/tests.md](guides/tests.md) holds the rules for a test, with a section
  each for Python and TypeScript.

## Use it

Install it with `/plugin install coding --marketplace rgant/claude-plugins`.

The install is the whole setup. Do not also import the guides from a
`CLAUDE.md`, because then each session loads them twice.

- A `SessionStart` hook adds each guide to the context of each new session, and
  again after a clear or a compact, with the path of the file above it. A
  resumed session keeps the text of the first run, so the hook skips it.
- A `SubagentStart` hook adds the same text to each subagent, because a fresh
  subagent does not get the context of a `SessionStart` hook. A fork inherits
  that context, and `Explore` only searches, so the hook skips both.

Codex and Gemini do not run these hooks, so a session that you start in either
one does not get these rules. To give a reviewer the same rules, name the guides
in `CODEX_REVIEW_STANDARDS` or `AGY_REVIEW_STANDARDS`. The setup sections of
[codex-review](../reviews/skills/codex-review/README.md) and
[gemini-review](../reviews/skills/gemini-review/README.md) give the values.

## Decisions

**A plugin of its own.** A rule about a test double is not a writing rule. A
user can want the code rules without the prose hooks, or the prose hooks without
the code rules.

**A hook loads the guides, not a `CLAUDE.md` import.** An eval run loads no
`CLAUDE.md`
([how runs are isolated](https://code.claude.com/docs/en/plugin-evals.md#how-runs-are-isolated)),
so an eval could not measure a rule that an import loads.

**The tests guide loads at the start of a session.** A pointer to the guide in
`standards.md` led to a read in 8 of the 18 sessions that edited a test file, so
the hook loads the text itself. A hook on the first edit of a test file would
save its tokens in other sessions. But that hook runs after the edit, so Claude
would write the first test without the guide.

**Rules about evidence and review text stay in `writing`.** The Assertions
section of [standards.md](../writing/standards.md) governs what a claim rests
on, in code work and in every other kind. The code review guide of `writing`
governs the text of a review.

## Adding a rule

Claude Code replaces hook context over 10,000 characters with a file path and a
preview. The guides share that limit, and
[tests/test_hooks.py](tests/test_hooks.py) fails if they pass it.

If a rule applies to one language or one kind of file, and the guides are near
the limit, give it its own guide. Load that guide with a hook on those files, as
the [accessibility](../accessibility/) plugin does.

## Measurement

The `tests` check in [tools/audit_sessions.py](../../tools/audit_sessions.py)
counts test edits that hold a pattern the tests guide warns about. It cannot
tell whether a test is worth its cost, so eval cases measure that rule. No case
measures the core.

`evals/` holds these cases for
[`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals.md):

- `log-field-write` asks for a one-line fix to a log line. Claude must add no
  test.
- `header-review` asks for a review of a one-line header change. Claude must ask
  for no test.
- `proration-write` asks for a fix to a calculation that no test covers. Claude
  must add a test. This case fails if the rule stops a test that matters.

[tests/test_eval_cases.py](tests/test_eval_cases.py) checks the cases with no
model call. To run them, follow
[Run the suite](../reviews/README.md#run-the-suite) in the `reviews` README. Use
`plugins/coding` as the target, and add
`--allow-tools Write Edit Bash --judge-model sonnet`.

The arm without the plugin lacks every coding rule, so it cannot show what one
rule does. To measure one rule, copy the plugin to a scratch folder and remove
the rule from the copy. Then run each version with `--ablation none`.

### Results

The runs used `claude-sonnet-5-6` and `claude-opus-5-6` on Claude Code 2.1.358,
on 2026-12-31. They compare the tests guide with and without the rule that asks
for a realistic accident. Each cell gives the runs that passed. All the runs
together cost $4.36.

| Case              | Sonnet, without | Sonnet, with | Opus, without | Opus, with |
| ----------------- | --------------- | ------------ | ------------- | ---------- |
| `log-field-write` | 0/3             | 1/3          | 0/3           | 3/3        |
| `header-review`   | 0/3             | 3/3          | 3/3           | 3/3        |
| `proration-write` | 3/3             | 3/3          | 3/3           | 3/3        |

In the `log-field-write` runs that fail with the rule, Sonnet names an unlikely
accident, such as a later change that moves the log call out of the loop. So on
Sonnet, read the accident that Claude names before you accept a test.
