# reviews

The `reviews` plugin holds these parts for code review:

- [guides/review-checks.md](guides/review-checks.md) holds the checks that every
  code review makes: the ticket, the living docs, reuse and standards, input
  validation, and the list of findings that the user decides on.
- [guides/second-opinion.md](guides/second-opinion.md) holds the steps that add
  a Gemini pass to a pull request review and record each pass in the ledger.
- [gemini-review](skills/gemini-review/README.md) is a skill that gets a second
  opinion from Gemini.
- [codex-review](skills/codex-review/README.md) is a skill that gets a second
  opinion from Codex, with the ChatGPT account that belongs to the repo. It runs
  only when you ask for it, and the ledger does not record its findings.
- [scripts/review_ledger.py](scripts/review_ledger.py) decides which extra
  passes a pull request review gets, and records what each review pass finds.

## Use it

Install it with `/plugin install reviews --marketplace rgant/claude-plugins`.

A `SessionStart` hook adds the review checks to the context of each session,
with a pointer to `second-opinion.md`. A `SubagentStart` hook adds the checks
alone to each subagent but a fork and `Explore`. A project can list its living
docs and its pattern sources in its own review guide, and the checks read that
list first.

A pull request review gets a Gemini pass only if you set `REVIEWS_GEMINI=on`,
because each Gemini review sends code to Google. The reviewer runs inside the
repository, so it can send each file that it reads, an ignored file such as
`.env.local` included. It also gets the review standards and the review guide.
With it on, Gemini reviews each pull request. The share `SAMPLE_RATE` of the
changes with no risk area also gets a second Claude pass. `SAMPLE_RATE` is in
[scripts/review_ledger.py](scripts/review_ledger.py). To turn Gemini on, add the
variable to `env` in `~/.claude/settings.json`.

The ledger is `review-ledger.jsonl` in `CLAUDE_PLUGIN_DATA`. A Bash call in a
session does not get that variable, so the hook puts it in the ledger command
that it prints. A probe plugin on Claude Code 2.1.348 showed the variable in its
`SessionStart` and `SubagentStart` hooks. If the hook does not have it, as in an
eval run, the ledger is
`~/.claude/plugins/data/reviews-rgant/review-ledger.jsonl`. To see what each
pass adds, ask Claude to run the ledger command with `report`. In a terminal,
run `review_ledger.py report` from the `scripts` folder of the plugin, through
`uv run --no-project --quiet --python ">=3.14"`, with the same
`CLAUDE_PLUGIN_DATA`. Add `--since <YYYY-MM-DD>` to count only the records from
that date on.

## Decisions

**A hook loads the guide.** A skill loads only when its description matches the
task, and the checks apply to every review. A plugin cannot load a `CLAUDE.md`
([plugins reference](https://code.claude.com/docs/en/plugins-reference.md#standard-layout)),
and an eval run loads no `CLAUDE.md` in either arm
([how runs are isolated](https://code.claude.com/docs/en/plugin-evals.md#how-runs-are-isolated)).
So a guide that a `CLAUDE.md` imports would be absent from each eval run, and
the eval could not measure it. The `SessionStart` hook adds the guide to each
session, review or not, as `additionalContext`
([SessionStart](https://code.claude.com/docs/en/hooks.md#sessionstart)).

Claude Code replaces an `additionalContext` over 10,000 characters with a file
path and a preview
([JSON output](https://code.claude.com/docs/en/hooks.md#json-output)), so the
guide must stay under that cap.
[tests/test_review_checks_hook.py](tests/test_review_checks_hook.py) checks it.
`claude plugin details reviews` reports no context cost for the hook, so its
token count leaves out the guide.

**Subagents get the guide too.** A review often hands its work to a subagent,
and a fresh subagent does not get the context of a `SessionStart` hook. So a
`SubagentStart` hook adds the guide without the pointer to `second-opinion.md`.
Only the main session runs the ledger, because a second gate run would start a
second Gemini pass. A fork inherits the context of its parent, and `Explore`
only searches, so the hook adds nothing for them. No eval case measures this
hook, because the main session copies the checks into the brief of the subagent.
The results below say more.

**The second-opinion steps load on demand.** Only a pull request review needs
them, but the hook text costs tokens in every session. So the hook gives a
pointer that names `second-opinion.md` and the reviews that need it. A compact
can drop the steps during a review, so the pointer also says to read them again.

The model can skip the read. Then it runs no gate, and `report` cannot count a
gate that never ran. If a pull request review leaves no record in the ledger,
suspect the pointer first. Claude Code can also ask for permission to read the
file, because it is outside the project. A `claude -p` session cannot ask, so
the read fails there unless the settings allow it.

**The hook names the ledger command.** Claude Code fills in
`${CLAUDE_PLUGIN_ROOT}` in a skill, but not in hook context. So the hook puts
the full command of `review_ledger.py` above the guide, next to the pointer. The
command also sets `CLAUDE_PLUGIN_DATA` when the hook has it, so each review
writes to one ledger.

**Gemini is off until you turn it on.** The plugin installs from a public
marketplace, and each Gemini review sends code to Google. A user must choose
that, so `review_ledger.py gate` prints `off` until `REVIEWS_GEMINI=on`.

**Gemini reviews each pull request, and a script picks the second Claude pass.**
With Gemini on, `review_ledger.py gate` sends each change to Gemini, so the
ledger gets enough records to judge the value of a second model. Of the changes
with no risk area, it picks the share `SAMPLE_RATE` for a second Claude pass in
a fresh subagent, by a hash of the repository, the pull request, and the commit.
So the rate does not depend on the model, and the ledger can compare a second
pass with a second model. A rerun keeps the risk areas of the earlier runs, so
one commit gets the same answer while the opt-in stays the same. After Gemini
ran on a commit, the gate prints `done`, so a repeat review does not spend the
quota again.

**The ledger shows a step that the model skipped.** The model runs the gate,
names the risk areas, and records the results, so it can forget a step. The
model names the areas because the plugin serves many repositories, and no list
of paths fits each one. Each pass records a status, so a pass with no findings
differs from a pass that never ran. `status` refuses a count of findings that
the ledger does not hold. `report` counts each pass that a gate called for and
that left no record.

**A held-out case judges each guide change.** If a case shows a gap and the
guide changes to close it, that case cannot show that the change works in other
code. So a new case for the same pattern, in unrelated code, judges the change.
Write that case before its first run, and do not change it after you see a
result.

**A regex grades each case.** The reviewer replies with JSON findings. The
pattern matches one finding object that holds every string of one target, such
as a file name and a setting name. A regex costs nothing and gives the same
verdict on each run. An `llm` grader would cost judge calls on each run, and its
verdict would change between runs.

**The private cases stay out of git.** `evals/private/` holds cases that come
from work code, and `.gitignore` excludes it.

## Measurement

`evals/` holds a suite for
[`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals.md). A
`-find` case holds a defect that the guide targets. Its `-clear` pair is the
same change made correct, so a finding there is a false positive. The
`empty-share-find` and `paid-share-find` cases have no `-clear` pair, because
they grade the advice on a real defect. Each case runs with the plugin and again
without it, and the result shows the difference.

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

Each cell gives the runs that passed. The `color-token` and `smtp-default` runs
used Claude Code 2.1.337 on 2026-12-04. The `flag-rename` and `webhook-secret`
runs used Claude Code 2.1.339 on 2026-12-07. The other runs used Claude Code
2.1.348 on 2026-12-15. A "not run" cell is an arm that the run left out with
`--ablation none`, or a model that the run did not use.

The runs of 2026-12-29 used `claude-sonnet-5-6`. The earlier runs kept no trace,
so their model IDs are unknown. The mean list price of a saved run is $0.049 on
Sonnet and $0.103 on Opus. At that price, the public suite with 3 runs in both
arms costs about $2.93 on Sonnet and $6.15 on Opus.

| Case                   | Sonnet, with | Sonnet, without | Opus, with | Opus, without |
| ---------------------- | ------------ | --------------- | ---------- | ------------- |
| `color-token-find`     | 3/3          | 0/3             | 3/3        | 3/3           |
| `smtp-default-find`    | 3/3          | 0/3             | 3/3        | 0/3           |
| `flag-rename-find`     | 3/3          | 1/3             | 3/3        | 3/3           |
| `webhook-secret-find`  | 3/3          | 0/3             | 3/3        | 0/3           |
| `smtp-default-clear`   | 3/3          | 3/3             | 3/3        | 3/3           |
| `color-token-clear`    | 3/3          | 3/3             | 3/3        | 3/3           |
| `flag-rename-clear`    | 3/3          | not run         | 3/3        | not run       |
| `webhook-secret-clear` | 3/3          | not run         | 3/3        | not run       |

On 2026-12-15, `flag-rename-agents-find` and `flag-rename-relay-find` had the
reviewer hand the review to a subagent. With the plugin, each brief to the
subagent told it to check the docs and the README, so the brief carried the
checks. So these cases could not show what the `SubagentStart` hook adds, and
the suite does not keep them.

On the same date, `false-premise-find` tested a docstring that claims a sort
that the code does not do. Its first run without the plugin passed 2 of 3. The
grader changed after that run, and the reruns passed 3 of 3 in each arm on
Sonnet and Opus. So the guide has no section for that pattern, and the suite
does not keep that case, its `-clear` pair, or the held-out pair
`stale-docstring`.

The "Before you post" section and the second-opinion steps came after the runs
in the table. With a guide that held both, each `-find` case passed 3 of 3 runs
on Sonnet with the plugin. The `-clear` cases also ran again on Sonnet with the
plugin, with that guide and with a copy that has no "Before you post" section:

| Case                   | Guide with "Before you post" | Guide without it |
| ---------------------- | ---------------------------- | ---------------- |
| `color-token-clear`    | 3/3                          | not run          |
| `smtp-default-clear`   | 3/3                          | not run          |
| `flag-rename-clear`    | 2/3, then 4/5                | 4/5              |
| `webhook-secret-clear` | 3/3                          | not run          |

`flag-rename-clear` gives a false finding in some runs with either guide, so its
failures do not show a regression from "Before you post".

On 2026-12-29, steps 5 to 7 joined "Before you post", and "The ticket" joined
the guide. Each cell gives the Sonnet runs with the plugin that passed, on
Claude Code 2.1.358:

| Case                   | Guide before the change | Guide after the change |
| ---------------------- | ----------------------- | ---------------------- |
| `empty-share-find`     | 0/3                     | 3/3                    |
| `paid-share-find`      | 3/3                     | 3/3                    |
| `color-token-find`     | 3/3                     | 3/3                    |
| `color-token-clear`    | 3/3                     | 3/3                    |
| `flag-rename-find`     | 3/3                     | 3/3                    |
| `flag-rename-clear`    | 2/3                     | 3/3, then 2/3          |
| `smtp-default-find`    | 3/3                     | 3/3                    |
| `smtp-default-clear`   | 3/3                     | 3/3                    |
| `webhook-secret-find`  | 3/3                     | 3/3                    |
| `webhook-secret-clear` | 3/3                     | 3/3                    |

`empty-share-find` and `paid-share-find` test steps 5 and 6. Each diff adds a
share that is `NaN` for a day with no order. In `empty-share-find`, that day
never comes and the script is about to go away, so the reviewer must list the
finding and recommend that the user not post it. With the guide before the
change, the reviewer gave an empty list in each run, so the user would not learn
of the defect. In `paid-share-find`, a payment job reads the number. The
reviewer must list the finding, and advice against it fails the case.

The graders of these two cases changed after their first runs, because the first
patterns read some advice to post as advice against it. The new patterns gave
the same verdict on each saved reply.

The step for a ticket that the reviewer cannot read joined the guide after the
first runs, so each case ran again with it. Only `flag-rename-clear` gave a
different result.

An earlier pair, `export-name`, used two exports in one millisecond. The
reviewer gave an empty list for its `-find` case with either guide, so it could
not separate them, and the suite does not keep it. No case measures "The
ticket", because no case has a ticket for the reviewer to read.

`smtp-default` is the held-out pair for step 4 of "Living docs". `flag-rename`
and `webhook-secret` are held-out pairs written before any run. `flag-rename`
tests steps 2 and 3: the diff renames a flag, and a runbook that the diff leaves
alone still shows `--out-dir`. `webhook-secret` tests step 4: the diff adds a
required setting, and its line in `.env.example` gives the form of the value but
no source. Each diff holds other plausible defects, and the prompt asks for a
normal review. Opus without the plugin reads the runbook and finds the
`flag-rename` defect, so that case separates the arms on Sonnet only. The Sonnet
run without the plugin that passed `flag-rename-find` names the cron job, not
the runbook. On Opus, each private find case passed 3 of 3 runs with the plugin
and 0 of 3 without it. On Sonnet, each private find case passed at most 1 run in
each arm. This held in a suite of 3 runs and in a suite of 5. The kept Sonnet
traces show the guide in each run with the plugin. In those runs, the reviewer
reports 1 or 2 findings, and it spends them on other defects.

On 2026-12-31, "Input validation" joined the guide. Its evidence is a replay of
two private pull requests, because public cases could not separate the guides.
In small synthetic projects, Sonnet and Opus found each API gap without the
section. In both pull requests, a form requires a name and the API accepts an
empty one. Each cell gives the runs that name the gap, on Claude Code 2.1.358:

| Pull request                              | Guide without the section | Rules that the diff adds or changes | Each rule in a changed form file |
| ----------------------------------------- | ------------------------- | ----------------------------------- | -------------------------------- |
| The diff changes the name rule            | 0/6                       | 6/6                                 | 4/4                              |
| The diff changes the form around the rule | 0/6                       | 0/6                                 | 4/4                              |

Half of the runs in each cell used Sonnet, and half used Opus. The last column
is step 1 as the guide has it. Step 1 includes rules that are older than the
diff, because the second pull request kept an old rule. With a correct API, no
run reported the name rule as absent: 3 Sonnet runs on a synthetic change, and a
run of each model on the first pull request after its API fix.

The section can displace another finding. In the first pull request, 2 of 3 Opus
runs without the section reported a possible double submit, and no Opus run with
it did. If a review of a form reports only a validation gap, ask for a second
pass.

### Run the suite

1. Remove `ANTHROPIC_API_KEY` from the shell with `unset ANTHROPIC_API_KEY`.
2. From the repository root, run this command:

   ```sh
   claude plugin eval plugins/reviews --scaffold --keep-temp --model sonnet --no-publish
   ```

3. To skip the private cases, add `--tag synthetic` after the target.
4. To run one case, add `--case <name>`. `--case` takes a glob
   ([choose what to evaluate](https://code.claude.com/docs/en/plugin-evals.md#choose-what-to-evaluate)).
   Claude Code 2.1.337 matches `*` in that glob, but a brace list or a character
   class matches no case. To run two cases that no `*` pattern separates, run
   the command once for each case.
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

An eval run is a `claude -p` child that inherits the credential variables of the
shell
([`env` field](https://code.claude.com/docs/en/plugin-evals.md#prompt-md-fields)).
If `ANTHROPIC_API_KEY` is set, a `-p` session always uses it. So the runs bill
the API account, not the subscription
([authentication precedence](https://code.claude.com/docs/en/authentication.md#authentication-precedence)).

A scaffold runs only with `--scaffold`
([seed the workspace](https://code.claude.com/docs/en/plugin-evals.md#add-setup-or-history-with-case-yaml)).
It gets only `PATH`, `HOME`, and `TMPDIR` from the shell, and it must end within
120 seconds. `--tag` takes a list, so a target after it reads as a tag
([choose what to evaluate](https://code.claude.com/docs/en/plugin-evals.md#choose-what-to-evaluate)).

If a case scores below `--threshold` in the with-arm, the command exits 1. The
default threshold is 1.0. The difference between the arms never changes the exit
code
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
but no reply
([read the results](https://code.claude.com/docs/en/plugin-evals.md#read-the-results)).
Each reply is in the `out/trace.jsonl` file of its run folder, and only
`--keep-temp` keeps that folder. Without it, a paid run keeps no reply to read.

1. Find the trace of each run in the `tracePath` fields of
   `aggregate-result.json`.
2. Print the reply of one run:

   ```sh
   jq -r 'select(.type=="result") | .result' <tracePath>
   ```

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
  call it
  ([remove a built-in tool](https://code.claude.com/docs/en/plugin-evals.md#disallow-tools)).
- `plugins: ["../.."]` names the plugin root. A private case sits one level
  deeper, so it uses `["../../.."]`
  ([the baseline arm shows no plugin](https://code.claude.com/docs/en/plugin-evals.md#the-baseline-arm-shows-no-plugin-or-delta-is-zero)).
- A grader pattern is a JavaScript regex. Case-insensitive matching uses
  `flags: i`, because an inline `(?i)` fails
  ([grader types](https://code.claude.com/docs/en/plugin-evals.md#grader-types)).
