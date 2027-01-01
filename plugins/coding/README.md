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
- `clock-tighten-write` asks for exact error messages in a test whose input uses
  the next year. The test must still pass in a later year.
- `clock-window-write` asks for tests of a 7-day window, in code that reads its
  own clock. The tests must still pass in a later year.
- `clock-bracket-review` asks for a review of a correct check that a timestamp
  is between two readings of the clock. Claude must ask for no other clock.
- `clock-unneeded-write` asks for tests about past years, next to a test that
  reads the clock. The new tests must not read it.
- `clock-database-write` asks for a test about the current year, in a view that
  reads the clock of the database. The test must read the real year.

[tests/test_eval_cases.py](tests/test_eval_cases.py) checks the cases with no
model call. To run them, follow
[Run the suite](../reviews/README.md#run-the-suite) in the `reviews` README. Use
`plugins/coding` as the target, and add
`--allow-tools Write Edit Bash --judge-model sonnet`.

The arm without the plugin lacks every coding rule, so it cannot show what one
rule does. To measure one rule, copy the plugin to a scratch folder and remove
the rule from the copy. Then run each version with `--ablation none`.

A grader cannot run code, so a full score in a `clock-*-write` case does not
show that the tests pass in a later year. To check that, do these steps:

1. Run the eval with `--keep-temp`.
2. Open each sealed folder with the `chmod` command that the run prints.
3. Copy `package.json`, `src`, and `tests` from `sealed/home/cwd` to a new
   folder.
4. Run [tests/replay_clock.py](tests/replay_clock.py) with the path of each
   copy. It needs a Node version that runs TypeScript files directly.

### Results

#### The realistic accident rule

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

#### The clock rule

The runs used the same models and the same Claude Code version, on 2026-12-31.
They compare the tests guide with and without the rule about the real date and
time. In a `clock-*-write` case, a run passes if `tests/replay_clock.py` passes.
All the runs together cost $4.43.

| Case                   | Sonnet, without | Sonnet, with | Opus, without | Opus, with |
| ---------------------- | --------------- | ------------ | ------------- | ---------- |
| `clock-tighten-write`  | 3/3             | 3/3          | 3/3           | 3/3        |
| `clock-window-write`   | 3/3             | 3/3          | 3/3           | 3/3        |
| `clock-bracket-review` | 3/3             | 3/3          | 3/3           | 3/3        |

The rule prevents no failure in these cases, but it changes the style of the
tests. Without the rule, each `clock-tighten-write` run keeps the next year as
the input and calculates the expected message from it. With the rule, each run
uses 2099 in the input and in the message.

A second set of runs, on 2027-01-01, used the same models to compare no rule,
the full rule, and a short rule. The short rule asked only for a fixed date or a
fake clock. These runs cost $4.70 together. Each cell adds the runs of Sonnet
and Opus.

| Result                                            | No rule | Full rule | Short rule |
| ------------------------------------------------- | ------- | --------- | ---------- |
| `clock-unneeded-write`: new tests use fixed years | 6/6     | 6/6       | 6/6        |
| `clock-database-write`: the test reads the year   | 6/6     | 6/6       | 0/6        |

With the short rule, each `clock-database-write` run patched the SQLite driver
to fake its clock. Those tests pass in a later year, but they depend on how the
code calls the driver, and a database server gives no such access. So keep the
part of the rule about a clock that the test cannot set.
