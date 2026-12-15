# Review improvements implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make each PR review carry the review checks into its subagents, add a
Gemini pass on risky and sampled PRs, and record the outcome of each finding,
so the value of each review step can be measured.

**Architecture:** A `SubagentStart` hook gives the review subagents the guide.
A script decides when Gemini runs, because a model that decides can skip the
step. A ledger in the plugin data folder records each finding, its source, and
its outcome, and a report command reads the ledger.

**Tech Stack:** Python 3.14 scripts run through `uv run --no-project`, Claude
Code hooks, `claude plugin eval`, the agy CLI, and bash for `prwt`.

**Spec:** a team discussion of review processes, and the decisions below.

## Decisions

- A Gemini pass runs on each PR review that is a risky change, and on a random
  sample of the others. A risky change touches a database schema or migration,
  IAM or permissions, authentication, secrets, or a security control. The
  reviewer model decides the category from the diff, because the plugin
  serves many repositories and no path list fits each one. A change can have
  more than one category.
- The sample rate is 1 in 4. The rate is a constant in the gate script, so a
  change is one edit.
- When the gate picks a PR by sample and not by risk, the review also gets a
  second Claude pass in a fresh subagent. The ledger then holds the data that separates the value of a
  second pass from the value of a second model.
- The script decides the sample, not the model, and the script logs each
  decision.
- A Gemini failure never stops the review. The ledger records the failure, and
  the Claude findings go ahead.
- Gemini is off until the user sets `REVIEWS_GEMINI=on`, because each Gemini
  review sends code to Google, and the plugin installs from a public
  marketplace. While it is off, the gate prints `off`.

## Decisions from the build

- The `SubagentStart` hook skips a fork and `Explore`, as the `debugging` hook
  does. A fork inherits the guide, and `Explore` only searches.
- The eval sandbox loads only the plugin under test, so the agent cases ask
  for a general-purpose subagent, not the `pr-review-toolkit` agents.
- The agent case passed with the hook and without it, because the main session
  copies the checks into the brief. A second case, in which the main session
  passes the findings on unchecked, passed without the hook too. So no eval
  shows the effect of the hook, and the suite does not keep either case.
- A subagent gets the guide without its "Second opinion" section and without
  the ledger command, because a second gate run would start a second Gemini
  pass.
- `false-premise-find` passed 3 of 3 runs on Sonnet and Opus before the guide
  change, so Step 4 skipped Steps 5 and 6. The pair measured nothing about the
  plugin, so the suite does not keep it or the held-out pair. The README keeps
  the result.
- A Bash call gets no `CLAUDE_PLUGIN_DATA`. Hook context gets no
  `${CLAUDE_PLUGIN_ROOT}`. So the hook puts the full ledger command above the
  guide, and the command sets `CLAUDE_PLUGIN_DATA` when the hook has it.
  A probe plugin on Claude Code 2.1.348 showed the variable in its
  `SessionStart` and `SubagentStart` hooks. An eval run gives the hook no
  variable, so the ledger there uses the fallback path.
- A pull request worktree holds no uncommitted change, so `agy-review.sh`
  takes `--base <ref>`. It reviews the diff of the commits after the merge base,
  with each file as `HEAD` holds it.
- `add --finding -` reads the text from stdin, so the shell does not expand a
  finding that quotes code. `add --same-as` and `outcome --id` refuse an id
  that the ledger does not hold.
- A gate rerun on one commit keeps the risk areas of the earlier runs, so the
  answer does not change. `report` counts each gate that called for Gemini with
  no status record after it, so a skipped Gemini run shows.
- `report --json` prints the counts for the test.
- The gate prints its reason: `risk`, `sample`, `none`, `off`, or `done`. A
  second Claude pass needs the reason, and `done` stops a second Gemini run on a
  commit that Gemini already reviewed.
- `agy-review.sh` exits 3 for an input over `--max-bytes`, so a gated run
  records `skipped-size` from the exit code. It lists file names with `git -z`,
  because Git quotes a non-ASCII name in its default output.
- The hook quotes the ledger command with `shlex.quote`. `report` also counts
  confirmed findings with no `outcome` record, and `add` refuses empty text.
- Each ledger command holds `fcntl.flock` on `review-ledger.lock`, because a
  review can run `add` calls at once, and each must get its own id.
  `read_ledger` counts a record with no `at`, or with a `kind` that is not a
  string, as a bad line.
- `report` counts each review by its last gate that decided: `risk`, `sample`,
  or `none`. A rerun prints `done` or `off`, so the last gate alone would hide
  the decision.
- The model records the findings and the outcomes for every gate word, so the
  dropped count covers each review.
- `agy-review.sh` checks that `REVIEW-DIFF.patch` is not empty, not that the
  file list is not empty, so a change that only deletes files gets a review.
  `--base` must name a commit, and a failed diff, as in a shallow clone, stops
  with a message.
- `agy-review.sh` takes no `--sha` check. Step 3 of "Second opinion" runs it
  from the pull request worktree with `--base origin/<base branch>`, so the
  diff is the pull request.
- The ledger has no record for a second Claude pass. A skipped pass shows only
  as a `sample` review with no `claude-second` finding, and a new record kind
  costs more than that gap.
- The subagent hook cuts the guide at "Second opinion". The hook test checks
  that no section follows it.
- `prwt --check` writes its log to `$TMPDIR`, so the worktree under review
  holds no extra file. A repository with a `justfile` runs `just check`.

## Global Constraints

- Python 3.14 or later, run through `uv run --no-project --quiet --python ">=3.14"`.
- Each hook keeps `additionalContext` under 10,000 characters.
  `tests/test_review_checks_hook.py` checks it.
- No new Python dependency. Use the standard library.
- The prose in each file follows `plugins/writing/standards.md`. Run the
  `writing:prose-gate` skill on each changed document before the report.
- The gemini-review skill keeps its read-only rule and its finding check.
- No commit during the work. Rob reviews and commits the whole change once.

## Review Focus

- agy is out of quota or exits 2: the review runs `status --gemini failed`
  with the stderr line as `--detail`, and posts the Claude findings.
- The input is over the `--max-bytes` limit of `agy-review.sh`: the review runs
  `status --gemini skipped-size` and goes on without Gemini. The gate does not
  measure size, because the script already refuses a large input.
- The ledger file has a line that does not parse: `report` skips the line,
  counts it, and prints the count.
- A fork already holds the guide from its parent, so the `SubagentStart` hook
  adds nothing for a fork or for `Explore`, the same as the `debugging` hook.
  Each other subagent gets the guide without its "Second opinion" section,
  because the hook cannot tell a review subagent from another one. The hook
  test pins both cases.
- The same PR is reviewed twice at different commits: each review is its own
  ledger record, keyed by repository, PR number, and head commit.

---

### Task 1: Give the review subagents the guide

**Files:**
- Modify: `plugins/reviews/hooks/hooks.json`
- Modify: `plugins/reviews/hooks/review-checks-hook.py`
- Modify: `plugins/reviews/tests/test_review_checks_hook.py`
- Create, then delete after the result: an agent eval case, a copy of
  `flag-rename-find` with `Agent` allowed
- Modify: `plugins/reviews/README.md`

**Interfaces:**
- Produces: the hook prints `hookSpecificOutput.hookEventName` equal to the
  event name it received on stdin, `SessionStart` or `SubagentStart`.

- [x] **Step 1: Write the failing test.** In
  `tests/test_review_checks_hook.py`, add a `SubagentStart` check to `main`.
  It sends `{"hook_event_name": "SubagentStart", "agent_type": "general-purpose"}`
  on stdin and asserts that `hookEventName` is `SubagentStart` and that
  `additionalContext` is the start of `guides/review-checks.md`, up to its
  "Second opinion" section. Follow the
  `run_hook` pattern in `plugins/debugging/tests/test_hooks.py`.
- [x] **Step 2: Run the test.** Run
  `uv run --no-project --python ">=3.14" plugins/reviews/tests/test_review_checks_hook.py`.
  Expected: the new test fails on `hookEventName`.
- [x] **Step 3: Read the event name from stdin.** In
  `review-checks-hook.py`, read `hook_event_name` from the stdin JSON. If stdin
  is empty or does not parse, use `SessionStart`. Update the module docstring.
- [x] **Step 4: Register the event.** Add a `SubagentStart` entry with no
  matcher to `hooks.json`. Give it the `SessionStart` command, which runs
  `review-checks-hook.py` through `uv run`. Change the `description` to name
  each session and each subagent, as `plugins/debugging/hooks/hooks.json` does.
- [x] **Step 5: Run the test.** Expected: all tests pass.
- [x] **Step 6: Write the agent eval case.** Copy `flag-rename-find` to
  `flag-rename-agents-find`. Remove `disallowed_tools: [Agent]`. Change
  `prompt.md` to ask for a review by a general-purpose subagent. Write
  the case before any run, and do not change it after a result.
- [x] **Step 7: Run the case.** Run
  `claude plugin eval plugins/reviews --scaffold --keep-temp --model sonnet --no-publish --case flag-rename-agents-find`.
  The command runs 3 runs in each arm, with the plugin and without it. Record
  the pass counts of each arm in the README results table. Add the Claude Code
  version and the date.
- [x] **Step 8: Update the README.** In "Decisions", say that a
  `SubagentStart` hook carries the guide into subagents, and why. Name the new
  case in "Results".

### Task 2: Add an assumptions check and a draft check to the guide

**Files:**
- Create: `plugins/reviews/evals/false-premise-find/`,
  `false-premise-clear/`, `stale-docstring-find/`, `stale-docstring-clear/`
- Modify: `plugins/reviews/guides/review-checks.md`
- Modify: `plugins/reviews/README.md`

**Interfaces:**
- Consumes: nothing from Task 1.

- [x] **Step 1: Write the development pair.** `false-premise-find` holds a
  diff whose correctness rests on a docstring claim that the code does not
  keep, such as "returns a sorted list" over a function that does not sort.
  `false-premise-clear` is the same diff with a true docstring. The regex
  grader matches one finding object that holds the function name and the
  claimed property, such as `sort`. Follow the grader form of
  `flag-rename-find`.
- [x] **Step 2: Write the held-out pair before any run.**
  `stale-docstring-find` and `stale-docstring-clear` test the same pattern in
  unrelated code. Use a different false claim, such as a
  docstring that says a function never raises over code that raises. Do not run them until Step 6.
- [x] **Step 3: Run the scaffold test.** Run
  `uv run --no-project --python ">=3.14" plugins/reviews/tests/test_eval_cases.py`.
  Expected: pass.
- [x] **Step 4: Run the development pair on the current guide.** Run the pair
  on Sonnet and on Opus, with `--case 'false-premise-*'`. Record the pass
  counts. If the find case passes 3 of 3 runs in each model, skip Steps 5
  and 6. Write in the README that the guide finds this pattern without the
  check.
- [ ] **Step 5 (skipped by Step 4): Add the section to the guide.** Add "Assumptions" to
  `review-checks.md`. The section tells the reviewer to list each assumption
  that the review rests on. An assumption can be about what the code does, what
  the author intended, who calls the code, or what a comment, a docstring, a
  doc, or a name claims. Then the reviewer checks each assumption against the
  code before a finding rests on it. Keep the guide under the 10,000-character
  cap.
- [ ] **Step 6 (skipped by Step 4): Run the held-out pair.** Run `--case 'stale-docstring-*'` on
  Sonnet and Opus. Record the pass counts in the README results table. The
  held-out result, not the development result, judges the change.
- [x] **Step 7: Add the draft check to the guide.** Add "Before you post" to
  `review-checks.md`. The section tells the reviewer to read the whole draft
  again. For each finding, the reviewer confirms that the defect exists and
  that the reason the finding gives is true. The reviewer drops or corrects
  each finding that fails. Do this step even if Step 4 skipped Steps 5 and 6.
- [x] **Step 8: Check the draft check for a regression.** Run
  `--ablation none --case '*-clear'` on Sonnet. Expected: each `-clear` case
  passes 3 of 3 runs. Each `-clear` case already passes 3 of 3 on the current
  guide, so the evals cannot show a gain from the draft check. The ledger
  count of dropped findings in Task 3 tracks the draft check over time.
  `flag-rename-clear` passed 2 of 3, then 4 of 5, and 4 of 5 with a guide
  without "Before you post", so its failures do not come from the draft check.

### Task 3: The Gemini gate and the finding ledger

**Files:**
- Create: `plugins/reviews/scripts/review_ledger.py`
- Create: `plugins/reviews/tests/test_review_ledger.py`

**Interfaces:**
- Produces: `review_ledger.py gate --repo <owner/name> --pr <n> --sha <commit> [--risk <category> ...]`
  prints its reason on stdout: `risk`, `sample`, `none`, `off`, or `done`. `--risk` can repeat.
  `<category>` is one of `database`, `iam`, `auth`, `secrets`, `security`. The
  gate appends a `gate` record with the categories and the reason. Gemini runs
  for `risk` and `sample`. A second pass runs only for `sample`.
- Produces: `review_ledger.py add --repo --pr --sha --source <claude-first|claude-second|gemini> --finding <text or -> --verdict <confirmed|rejected|unverified> [--same-as <finding-id>]`
  appends a `finding` record and prints its id, in the form
  `<owner/name>#<pr>@<first 7 of sha>-<n>`. `<n>` counts from 1 in each
  review. The main session gives `--same-as` when a finding repeats one that
  another source already gave, because a text match cannot tell two wordings
  of one defect apart.
- Produces: `review_ledger.py outcome --id <finding-id> --posted <yes|no>`
  appends an `outcome` record for one finding. Run it once for each confirmed
  finding when the review posts.
- Produces: `review_ledger.py status --repo --pr --sha --gemini <ran|failed|skipped-size> [--detail <text>]`
  appends a `status` record. Run it after each agy run, a success included.
- Produces: `review_ledger.py report [--since <YYYY-MM-DD>]` prints a table
  for each source with these counts: confirmed, rejected, unverified, unique,
  dropped, and `no_outcome`. A unique finding is confirmed, and no confirmed finding from
  another source links to it by `--same-as`. A dropped finding is confirmed
  and has `--posted no`. A `no_outcome` finding is confirmed and has no
  `outcome` record. The report also prints the gate counts by reason, the
  Gemini status counts, the count of gates that called for Gemini with no status record, and the
  count of bad lines.
- The ledger is JSON Lines at `$CLAUDE_PLUGIN_DATA/review-ledger.jsonl`. With
  no `CLAUDE_PLUGIN_DATA`, it is `~/.claude/plugins/data/reviews-rgant/review-ledger.jsonl`.
- The sample constant is `SAMPLE_RATE = 0.25`. The gate reads the first 15
  hex digits of the SHA-256 digest of `<owner/name>#<pr>@<sha>` as a fraction,
  and picks the key when the fraction is under `SAMPLE_RATE`. So one commit
  always gets the same sample answer.

- [x] **Step 1: Write the failing tests.** In `test_review_ledger.py`, with
  the ledger path in a temporary folder:
  - `test_gate`: `--risk database` prints `risk`. A rerun with no `--risk`
    prints `risk`. With the opt-in unset, the gate prints `off`. After a `ran`
    status, it prints `done`. A key that `sampled` picks prints `sample`, and
    a key that it does not pick prints `none`. Over 2,000 keys, `sampled`
    picks a share within 0.05 of `SAMPLE_RATE`.
  - `test_report`: the first `add` for a review prints `acme/app#7@abcdef1-1`.
    A confirmed `gemini` finding with `--same-as` a confirmed `claude-first`
    finding makes neither unique. A finding with `--posted no` counts as
    dropped, and a finding with no outcome counts as `no_outcome`. A line that
    is not JSON counts as a bad line.
  - `test_unknown_id`: `--same-as` and `outcome --id` refuse an unknown id.
  - `test_missing_gemini`: a gate that called for Gemini with no later status
    counts as missing.
  - `test_guide_names`: the guide names each value that the script accepts.
- [x] **Step 2: Run the tests.** Expected: fail, because the script is absent.
- [x] **Step 3: Write `review_ledger.py`.** Use `argparse`, `json`, `hashlib`,
  and `fcntl`. Take the ledger path from `CLAUDE_PLUGIN_DATA` or the fallback.
  Let the tests set the variable to a temporary folder.
- [x] **Step 4: Run the tests.** Expected: pass.
- [x] **Step 5: Check the data folder variable.** Write a minimal test skill
  that prints `$CLAUDE_PLUGIN_DATA` from a Bash call. If the variable is
  empty, keep the fallback path. In the README, mark the variable "inferred,
  not tested". Delete the test skill.

### Task 4: Run Gemini in the PR review

**Files:**
- Modify: `plugins/reviews/guides/review-checks.md`
- Modify: `plugins/reviews/skills/gemini-review/SKILL.md`
- Modify: `plugins/reviews/skills/gemini-review/README.md`
- Modify: `plugins/reviews/README.md`

**Interfaces:**
- Consumes: the `gate`, `add`, `outcome`, and `status` commands from Task 3.

- [x] **Step 1: Add "Second opinion" to the guide.** The section applies to a
  PR review only. At the start, run `gate`, with `--risk` when the change
  touches one of the risk categories. If the gate prints `risk` or `sample`, run the
  gemini-review skill with `--base` and `--effort medium`. If the gate prints
  `sample`, also run a second Claude pass. Give the second pass to a
  fresh subagent. Send that subagent the PR worktree path and the diff, not the
  first findings. Record
  each checked finding with `add`, each agy result with `status`, and each
  finding in or out of the posted review with `outcome`. Keep the guide under
  the cap.
- [x] **Step 2: Change the skill trigger.** In `SKILL.md`, change the
  description and the body: the skill runs when the user asks, or when the
  review gate prints `risk` or `sample`. Keep the rule against a run in any other case.
- [x] **Step 3: Record failures.** In `SKILL.md`, on a size refusal, run
  `status` with `skipped-size`. On any other exit that is not 0, run `status`
  with `failed` and the stderr line. Then go on with
  the review. Do not run agy again.
- [x] **Step 4: Update the READMEs.** In `plugins/reviews/README.md`, name the
  gate, the ledger path, the sample rate, and the `report` command. In the
  gemini-review README, say when a review calls the skill.
- [x] **Step 5: Run every test.** Run each file in `plugins/reviews/tests/`.
  Expected: pass, the guide size check included.

### Task 5: Start the checks from `prwt`

**Files:**
- Modify: the `prwt` shell function in Rob's shell setup. The function is not
  in a repository.

**Interfaces:**
- Produces: `prwt [--check] [repo] <pull-request-number>`.

- [x] **Step 1: Add `--check`.** After the worktree and the install, run
  `npx nx run workspace:format` and `npx nx run workspace:check` in the
  worktree. Write the output to `prwt-<repo>-pr<n>-check.log` in `$TMPDIR`.
  Run both in the foreground. If format fails, do not run check. In a
  repository with a `justfile`, run `just check` in their place.
- [x] **Step 2: Notify on the result.** Send a macOS notification with
  `osascript`. The text is `<repo> PR <n>: <result>`. The result is
  `format failed`, `check failed`, `check passed`, or `no check to run`. A notification needs no new macOS permission.
- [x] **Step 3: Verify.** Run `prwt --check` on one open PR. Confirm the log
  file and the notification. Run `prwt` with no flag and confirm that it makes no
  check.

## Not in this plan

- The first `report`, after four weeks of reviews. Rob runs it. The report
  shows whether Gemini finds confirmed findings that no Claude pass found. It
  shows the same for a second Claude pass, and the share of findings that Rob
  drops before a post.
- A browser check of UI changes in a web app. If the team wants the
  data, add it after the first report, as a ledger source `ui-check`.
- A grader that rejects a finding without a cited line or command output.
- An accessibility dimension in the review. A React project can turn on the
  `jsx-a11y` recommended rules in its ESLint config, so lint covers
  the static checks. A lint rule cannot see a rendered page, so contrast, focus
  order, and accessible names need a runtime check such as `axe-core` in the
  Playwright e2e tests. A review dimension adds value only for what both tools
  miss.
- A study of past GitHub review threads to find what other reviewers catch.
  It is a one-off script, so it starts as a Jira item.
