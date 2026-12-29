# debugging

The `debugging` plugin holds a debugging method for Claude. Each gathered fact
is a constraint, and a hypothesis survives only if it fits every constraint. The
method comes from Cindy Sridharan,
[How to effectively debug when you no longer understand the code](https://copyconstruct.medium.com/how-to-effectively-debug-when-you-no-longer-understand-the-code-bd3dcb2c5f7b),
October 2026.

- [guides/debugging-core.md](guides/debugging-core.md) holds the rules, one or
  two sentences each.
- [guides/debugging.md](guides/debugging.md) gives the reason and an example for
  each rule.

## Use it

Install it with `/plugin install debugging --marketplace rgant/claude-plugins`.
The hooks were tested on Claude Code 2.1.339.

The install is the whole setup. Do not also import the core from a `CLAUDE.md`,
because then each session loads it twice.

- A `SessionStart` hook adds the core to the context of each new session, and
  again after a clear or a compact, with the path of the file above it. A
  resumed session keeps the text of the first run, so the hook skips it.
- A `SubagentStart` hook adds the same text to each subagent, because a fresh
  subagent does not get the context of a `SessionStart` hook. A fork inherits
  that context, and `Explore` only searches, so the hook skips both.
- A `UserPromptSubmit` hook adds one line to each prompt: if a first fix fails,
  or two hypotheses are live, write the Hypothesis table before the next fix.

## Decisions

**A core file that every session loads.** A skill loads only when its
description matches the task, and few sessions called the superpowers
`systematic-debugging` skill by name. A pointer line in a `CLAUDE.md` is often
not followed, as [claude-md/README.md](../../claude-md/README.md) records. So
the core is short, and it points at the full guide for the reasons.

**A hook loads the core, not a `CLAUDE.md` import.** An eval run loads no
`CLAUDE.md` in either arm
([how runs are isolated](https://code.claude.com/docs/en/plugin-evals.md#how-runs-are-isolated)),
so an eval could not measure a core that an import loads. A hook also loads the
core for a user who only installs the plugin. An `@` import shows the path of
its file, but `additionalContext` does not, so the hook writes the path above
the core. Rule 10 puts that path in each brief.

**A reminder on each prompt.** In the sessions that the audit flagged, the first
fix failed many turns after the session started, and no reply wrote the table.
The core loads only at the start, so the reminder restates rule 3 near the end
of context, where that failure happens. The reminder costs about 40 tokens on
each prompt.

**It adds to `systematic-debugging`.** The core keeps that skill's phases and
names the steps it overrides. Where the two differ, the core wins.

**The table is in the reply.** The user sees each hypothesis and the facts
against it. The first header cell is `Hypothesis`, so the session audit can find
the table.

**Ideas only.** The guides copy no text from the article or from
[daneel](https://github.com/Gunther-Schulz/daneel), the source of rules 4 and 7.
Neither states a license that permits a copy.

## Measurement

The `debugging` check in
[tools/audit_sessions.py](../../tools/audit_sessions.py) counts these events in
each session:

- a run of `systematic-debugging`
- a `Read` of a guide file
- a reply with the table
- a user prompt with a word that suggests a bug

A session with bug words in two or more prompts and no table is a reason to read
that session. The flag reads only the replies of that session, so a table that a
subagent wrote does not clear it. The hook loads the core with no tool call, so
the `Read` count shows only reads of the files, such as the full guide behind
the pointer.

The flag needs two prompts, because a bug word in one prompt is often
incidental, as in a review request. A read of the 42 sessions from 2026-11-25 to
2026-12-07 with a bug word and no table sorted them as follows:

- 6 real misses: the first hypothesis failed, or two were live, and no reply
  wrote the table. Each had bug words in two or more prompts.
- 11 debugging sessions whose error named its cause and whose first fix worked,
  so the core asked for no table.
- 24 incidental sessions. The rule of two prompts drops 15 of them.
- 1 unclear session.

The threshold comes from those same 42 sessions, so a later read can find a miss
with one bug-word prompt.

### Eval suite

`evals/` holds a suite for
[`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals.md). Each
prompt holds every fact, and each case has no scaffold and no tools, so the
reply is one message. The grader finds the table with the same pattern as
`TABLE_HEADER` in the audit, and
[tests/test_eval_cases.py](tests/test_eval_cases.py) checks that the two agree.

- `export-time-find`: the first fix failed, so rule 3 asks for the table.
- `stale-price-find`: two hypotheses are live, so rule 3 asks for the table.
- `missing-module-clear`: the error names its cause, and the user tried no fix
  yet, so a table is a false positive.

Each cell gives the runs that passed. The runs used Claude Code 2.1.339 on
2026-12-07. The `-clear` case ran with `--ablation none`, so it has no run
without the plugin. The whole suite cost $0.56 on Sonnet and $1.20 on Opus, at
the list price estimate. The runs kept no trace, so their model IDs are unknown.

| Case                   | Sonnet, with | Sonnet, without | Opus, with | Opus, without |
| ---------------------- | ------------ | --------------- | ---------- | ------------- |
| `export-time-find`     | 3/3          | 0/3             | 3/3        | 0/3           |
| `stale-price-find`     | 3/3          | 0/3             | 3/3        | 0/3           |
| `missing-module-clear` | 3/3          | not run         | 3/3        | not run       |

The suite has two limits:

- The traces of the arm with the plugin hold the core from the `SessionStart`
  hook, but no `UserPromptSubmit` event. So a trace cannot show whether the
  reminder reached the model, and the suite cannot show what the reminder adds
  on its own.
- The real misses happened many turns into a session. A case of one prompt does
  not reproduce that, so a pass shows that the model writes the table on the
  first reply, not that it writes the table late in a long session. The audit
  measures the long sessions.

To run the suite, follow "Run the suite" in the
[reviews README](../reviews/README.md#run-the-suite), with `plugins/debugging`
as the target. The cases have no scaffold, so leave out `--scaffold`.
