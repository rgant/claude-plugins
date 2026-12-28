---
name: gemini-review
description: Use when the user asks for a Gemini review or a second opinion from Gemini, or a review "with agy" or "with Antigravity", or when the ledger gate of a pull request review prints `risk`, `gemini` or `sample`. It reviews uncommitted changes, the commits of a pull request, files, folders, or a design or plan document. Read-only. Never use it in any other case, because each run sends code to Google and spends the user's Gemini quota.
---

# Gemini review

Get a read-only review from Gemini through the Antigravity CLI (`agy`). Then check every finding against the real code before you report it. The user wants findings the code supports, not a relay of model output.

## Run the review

Run the script from inside the repo to review. Run it in the background, because a review takes minutes.

```bash
${CLAUDE_PLUGIN_ROOT}/skills/gemini-review/scripts/agy-review.sh --uncommitted src/retry.py tests/test_retry.py
${CLAUDE_PLUGIN_ROOT}/skills/gemini-review/scripts/agy-review.sh --base origin/main
${CLAUDE_PLUGIN_ROOT}/skills/gemini-review/scripts/agy-review.sh path/to/file.py path/to/folder
${CLAUDE_PLUGIN_ROOT}/skills/gemini-review/scripts/agy-review.sh --focus "check the retry bounds" docs/x-design.md
```

- In a pull request worktree, give `--base origin/<base branch>`. A local base branch can be out of date. Then the diff holds commits that are not in the pull request.
- Name the paths of the change under review. Review all uncommitted changes only when the user asks for it, because the working tree can hold large work in progress.
- Give `--focus` when the user named a concern.
- Give `--model` or `--effort` only when the user names one. The script uses the model in the user's agy settings.

## Read the result

The last stdout line is the run folder. If the script exits 0, read `review.md` in it. After any other exit, `review.md` can be empty because Gemini never finished, so never report "no findings".

| Exit      | Meaning                                                   | Tell the user                                              | Ledger result   |
| --------- | --------------------------------------------------------- | ---------------------------------------------------------- | --------------- |
| 0         | The review is complete.                                   | The report below.                                          | `ran`           |
| 1         | The input or the setup is wrong.                          | The stderr line.                                           | `failed`        |
| 2         | The review is incomplete.                                 | The stderr line.                                           | `failed`        |
| 3         | The input is over `--max-bytes`.                          | The size. Ask for a smaller target.                        | `skipped-size`  |
| 4         | The Gemini quota is low, or it ran out during the review. | The stderr lines, with the percent left or the reset time. | `skipped-quota` |
| Any other | Something stopped the script.                             | The exit status and the last stderr line.                  | `failed`        |

- After a failure, do not run the script again without the user's approval. Do not raise `--max-bytes` on your own.
- If the ledger gate picked this review, do not ask. Record the result with `ledger status`, as `${CLAUDE_PLUGIN_ROOT}/guides/second-opinion.md` says. Then go on with the review.
- If the script says that the repo changed during the review, compare the two state files that it names. Tell the user what changed. Do not undo it.
- If the script says that the reviewer tried to edit files, tell the user which files. agy refused each edit.

## Check each finding

The reviewer read the real repo, and its paths are relative to the repo root. For each finding:

1. Read the cited lines.
2. Confirm the quoted code exists there.
3. Trace the failure it claims. If code or a test can settle it, run it.
4. Classify it: **confirmed**, **rejected** (give the reason in one sentence), or **unverified** (name the check that can settle it).

Do not fix anything. The user decides what to change.

## Report

Lead with the count of confirmed findings. List the confirmed findings, ranked by severity, with `file:line` and the fix. Then list the rejected and unverified findings in one line each. If the review has a 'Missing context' heading, name the files under it. Name the run folder, so the user can read the raw review.
