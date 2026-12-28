---
name: codex-review
description: Use when the user asks for a Codex review, a ChatGPT review, or a second opinion from OpenAI. It reviews uncommitted changes, the commits of a pull request, files, folders, or a design or plan document. Read-only. Never use it in any other case, because each run sends code to OpenAI and spends the user's Codex allowance.
---

# Codex review

Get a read-only review from Codex with the ChatGPT account that belongs to the repo. Then check every finding against the real code before you report it. The user wants findings the code supports, not a relay of model output.

## Run the review

Run the script from inside the repo to review. Run it in the background, because a review takes minutes.

```bash
${CLAUDE_PLUGIN_ROOT}/skills/codex-review/scripts/codex-review.sh --uncommitted src/retry.py tests/test_retry.py
${CLAUDE_PLUGIN_ROOT}/skills/codex-review/scripts/codex-review.sh --base origin/main
${CLAUDE_PLUGIN_ROOT}/skills/codex-review/scripts/codex-review.sh --focus "check the retry bounds" docs/x-design.md
```

- In a pull request worktree, give `--base origin/<base branch>`. A local base branch can be out of date. Then the diff holds commits that are not in the pull request.
- Name the paths of the change under review. Review all uncommitted changes only when the user asks for it. The working tree can hold large work in progress.
- Give `--focus` when the user named a concern.
- Give `--model` or `--effort` only when the user names one.

## Read the result

The last stdout line is the run folder. If the script exits 0, read `review.md` in it.

- If the script exits 1, tell the user the stderr line. If it names an account, a login or a workspace, stop. Do not edit the accounts file or a Codex home, and do not run a login. The user decides which account can read a repo.
- If the script exits 2, tell the user the cause that it printed. Never report "no findings". Do not run it again without the user's approval.
- After any other exit, tell the user the exit status and the last stderr line. Never report "no findings".
- If the script says that it skipped a file, name the file in the report. Codex did not get that file for review.

## Check each finding

For each finding:

1. Read the cited lines.
2. Confirm the quoted code exists there.
3. Trace the failure it claims. If code or a test can settle it, run it.
4. Classify it: **confirmed**, **rejected** (give the reason in one sentence), or **unverified** (name the check that can settle it).

Judge the severity yourself, because Codex can rank an unlikely case first. Do not fix anything. The user decides what to change.

## Report

List the confirmed findings, ranked by severity, with `file:line` and the fix. Then list the rejected and unverified findings in one line each. If the review has a 'Missing context' heading, name the files under it. Name the run folder, so the user can read the raw review.
