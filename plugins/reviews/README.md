# reviews

The `reviews` plugin holds two things for code review:

- [guides/review-checks.md](guides/review-checks.md) holds the checks that
  every code review makes: living docs, and reuse and standards.
- [gemini-review](skills/gemini-review/README.md) is a skill that gets a second
  opinion from Gemini.

## Use it

Install it with `/plugin install reviews --marketplace rgant/claude-plugins`.

A `SessionStart` hook adds the guide to the context of each session. A project
can list its living docs and its pattern sources in its own review guide, and
the checks read that list first.

## Decisions

**A hook loads the guide.** A skill loads only when its description matches
the task, and the checks apply to every review. A plugin cannot load a
`CLAUDE.md` ([plugins reference](https://code.claude.com/docs/en/plugins-reference.md#standard-layout)),
and an eval run loads no `CLAUDE.md` in either arm
([how runs are isolated](https://code.claude.com/docs/en/plugin-evals.md#how-runs-are-isolated)).
So a guide that a `CLAUDE.md` imports would be absent from each eval run, and
the eval could not measure it. The `SessionStart` hook adds the guide to each
session, review or not, as `additionalContext`
([SessionStart](https://code.claude.com/docs/en/hooks.md#sessionstart)).

Claude Code replaces an `additionalContext` over 10,000 characters with a file
path and a preview ([JSON output](https://code.claude.com/docs/en/hooks.md#json-output)),
so the guide must stay under that cap.
[tests/test_review_checks_hook.py](tests/test_review_checks_hook.py) checks
it. `claude plugin details reviews` reports no context cost for the hook, so
its token count leaves out the guide.

**A held-out case judges each guide change.** If a case shows a gap and the
guide changes to close it, that case cannot show that the change works in other
code. So a new case for the same pattern, in unrelated code, judges the
change. Write that case before its first run, and do not change it after you
see a result.

**A regex grades each case.** The reviewer replies with JSON findings. The
pattern matches one finding object that holds every string of one target, such
as a file name and a setting name. A regex costs nothing and gives the same
verdict on each run. An `llm` grader would cost judge calls on each run, and
its verdict would change between runs.

**The private cases stay out of git.** `evals/private/` holds cases that come
from work code, and `.gitignore` excludes it.

## Measurement

`evals/` holds a suite for
[`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals.md). A
`-find` case holds a defect that the guide targets. Its `-clear` pair is the
same change made correct, so a finding there is a false positive. Each case
runs with the plugin and again without it, and the result shows the
difference.

Each case folder holds these files:

- `prompt.md` holds the review request, with the diff of the change.
- `case.yaml` names the case and its scaffold.
- `scaffold.sh` writes the repository after the change into the workspace.
- `graders/` holds the regex grader. A `-clear` grader passes when the pattern
  is absent.

[tests/test_eval_cases.py](tests/test_eval_cases.py) runs each scaffold and
checks that the diff in `prompt.md` matches the files that it writes. It runs
the private cases too, when they exist.

### Results

Each cell gives the runs that passed. The `color-token` and `smtp-default`
runs used Claude Code 2.1.337 on 2026-12-04. The `flag-rename` and
`webhook-secret` runs used Claude Code 2.1.339 on 2026-12-07. The new `-clear`
cases ran with `--ablation none`, so they have no run without the plugin.

| Case | Sonnet, with | Sonnet, without | Opus, with | Opus, without |
| --- | --- | --- | --- | --- |
| `color-token-find` | 3/3 | 0/3 | 3/3 | 3/3 |
| `smtp-default-find` | 3/3 | 0/3 | 3/3 | 0/3 |
| `flag-rename-find` | 3/3 | 1/3 | 3/3 | 3/3 |
| `webhook-secret-find` | 3/3 | 0/3 | 3/3 | 0/3 |
| `smtp-default-clear` | 3/3 | 3/3 | 3/3 | 3/3 |
| `color-token-clear` | 3/3 | 3/3 | 3/3 | 3/3 |
| `flag-rename-clear` | 3/3 | not run | 3/3 | not run |
| `webhook-secret-clear` | 3/3 | not run | 3/3 | not run |

`smtp-default` is the held-out pair for step 4 of "Living docs".
`flag-rename` and `webhook-secret` are held-out pairs written before any run.
`flag-rename` tests steps 2 and 3: the diff renames a flag, and a runbook that
the diff leaves alone still shows `--out-dir`. `webhook-secret` tests step 4:
the diff adds a required setting, and its line in `.env.example` gives the form
of the value but no source. Each diff holds other plausible defects, and the
prompt asks for a normal review. Opus without the plugin reads the runbook and
finds the `flag-rename` defect, so that case separates the arms on Sonnet only.
The Sonnet run without the plugin that passed `flag-rename-find` names the
cron job, not the runbook. On Opus, each
private find case passed 3 of 3 runs with the plugin and 0 of 3 without it. On
Sonnet, each private find case passed at most 1 run in each arm. This held in
a suite of 3 runs and in a suite of 5. The kept Sonnet traces show the guide in each run
with the plugin. In those runs, the reviewer reports 1 or 2 findings, and it
spends them on other defects.

### Run the suite

1. Remove `ANTHROPIC_API_KEY` from the shell with `unset ANTHROPIC_API_KEY`.
2. From the repository root, run
   `claude plugin eval plugins/reviews --scaffold --keep-temp --model sonnet --no-publish`.
3. To skip the private cases, add `--tag synthetic` after the target.
4. To run one case, add `--case <name>`. `--case` takes a glob
   ([choose what to evaluate](https://code.claude.com/docs/en/plugin-evals.md#choose-what-to-evaluate)).
   Claude Code 2.1.337 matches `*` in that glob, but a brace list or a
   character class matches no case. To run two cases that no `*` pattern
   separates, run the command once for each case.
5. To set a spending cap, add `--max-cost-usd <usd>`. The cap limits the list
   price estimate of the run, not the plan usage. Runs that already started
   finish, so the spend can pass the cap. If a run does not start, the command
   exits 2 with partial results
   ([command options](https://code.claude.com/docs/en/plugin-evals.md#command-options)).
6. To check false positives only, add `--ablation none --case '*-clear'`. A
   `-clear` case checks only for a false positive. The run without the plugin
   adds cost and no information. `--ablation none` runs one arm
   ([score against the no-plugin baseline](https://code.claude.com/docs/en/plugin-evals.md#compare-against-a-no-plugin-baseline)).
7. Read the replies with the steps in "Read the replies".

An eval run is a `claude -p` child that inherits the credential variables of
the shell ([`env` field](https://code.claude.com/docs/en/plugin-evals.md#prompt-md-fields)).
If `ANTHROPIC_API_KEY` is set, a `-p` session always uses it. So the runs bill
the API account, not the subscription
([authentication precedence](https://code.claude.com/docs/en/authentication.md#authentication-precedence)).

A scaffold runs only with `--scaffold`
([seed the workspace](https://code.claude.com/docs/en/plugin-evals.md#add-setup-or-history-with-case-yaml)).
It gets only `PATH`, `HOME`, and `TMPDIR` from the shell, and it must end
within 120 seconds.
`--tag` takes a list, so a target after it reads as a tag
([choose what to evaluate](https://code.claude.com/docs/en/plugin-evals.md#choose-what-to-evaluate)).

If a case scores below `--threshold` in the with-arm, the command exits 1. The
default threshold is 1.0. The difference between the arms never changes the exit code
([command options](https://code.claude.com/docs/en/plugin-evals.md#command-options)).
Exit 1 has other causes too, for example:

- A case file does not load.
- A run ends on an API error.
- An option is not valid.

A line on stderr names the cause
([the run exits 1 but the results look fine](https://code.claude.com/docs/en/plugin-evals.md#the-run-exits-1-but-the-results-look-fine)).
After exit 1, read stderr before you conclude that a case missed.

### Read the replies

The results folder, `evals/results/<timestamp>/`, holds `aggregate-result.json`
and `report.html`. They hold the scores, the prompts, and the grader verdicts,
but no reply ([read the results](https://code.claude.com/docs/en/plugin-evals.md#read-the-results)).
Each reply is in the `out/trace.jsonl` file of its run folder, and only
`--keep-temp` keeps that folder. Without it, a paid run keeps no reply to read.

1. Find the trace of each run in the `tracePath` fields of
   `aggregate-result.json`.
2. Print the reply of one run with
   `jq -r 'select(.type=="result") | .result' <tracePath>`.
3. Copy each trace that you want to keep out of the temp folder.
4. Do not run git in a kept folder. The run seals the folder, and its warning
   forbids git there.

### Write a case

1. Copy a case folder, and change the name in `case.yaml`.
2. In `scaffold.sh`, write the repository after the change.
3. Put the unified diff of the change in `prompt.md`.
4. Run `tests/test_eval_cases.py`.

These settings in each case have a reason that the files do not show:

- `disallowed_tools: [Agent]` keeps the reviewer from giving the review to a
  subagent. A case that leaves `Agent` out of `allowed_tools` still lets Claude
  call it ([remove a built-in tool](https://code.claude.com/docs/en/plugin-evals.md#disallow-tools)).
- `plugins: ["../.."]` names the plugin root. A private case sits one level
  deeper, so it uses `["../../.."]`
  ([the baseline arm shows no plugin](https://code.claude.com/docs/en/plugin-evals.md#the-baseline-arm-shows-no-plugin-or-delta-is-zero)).
- A grader pattern is a JavaScript regex. Case-insensitive matching uses
  `flags: i`, because an inline `(?i)` fails
  ([grader types](https://code.claude.com/docs/en/plugin-evals.md#grader-types)).
