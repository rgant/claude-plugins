# Second opinion

These steps apply when the user asks for a review of a GitHub pull request.
Gemini reviews a change only if the user sets `REVIEWS_GEMINI=on`. A ledger
records what each pass finds.

In the steps, `ledger` is the review ledger command that the `SessionStart` hook
of the `reviews` plugin puts in the context. `<review>` means
`--repo <owner/name> --pr <n> --sha <hash>`, with the full 40-character hash of
the head commit.

1. Find the risk areas that the change touches:
   - `database`: a schema or a migration
   - `iam`: IAM or permissions
   - `auth`: authentication
   - `secrets`
   - `security`: a security control
2. Before the review, run `ledger gate <review>` once. Add `--risk <area>` for
   each area from step 1. The gate prints one word:
   - `risk` or `gemini`: Gemini reviews the change.
   - `sample`: Gemini and a second Claude pass review the change.
   - `off`: the user did not turn Gemini on.
   - `done`: Gemini already reviewed this commit.

   Whatever the gate prints, record the findings, the results and the outcomes
   with steps 5 to 10.
3. If the gate prints `risk`, `gemini`, or `sample`, run the `gemini-review`
   skill from the pull request worktree. Give it `--base origin/<base branch>`.
4. If the gate prints `sample`, also run a second Claude pass. Give it to a
   fresh subagent with the worktree path and the diff. Do not send it the
   first findings.
5. Check each finding of each pass against the code. Record each one with
   `ledger add <review> --source <source> --verdict <verdict> --finding -`.
   `<source>` is `claude-first`, `claude-second`, or `gemini`. `<verdict>` is
   `confirmed`, `rejected`, or `unverified`. The command prints the id of the
   finding.
6. Send the finding text on stdin with a quoted heredoc, such as
   `<<'LEDGER_END'`. The quotes stop the shell from expanding `$(...)` in the
   text. The text must not hold a line that is only the delimiter.
7. If a finding repeats a finding of another pass, record the other finding
   first. Then add `--same-as <id>` with the id that the first record printed.
8. After you record the findings of a pass, run
   `ledger status <review> --source <source> --result <result>`. Run it for each
   pass, a pass with no findings included. `<result>` is `ran`, `failed`,
   `skipped-size`, or `skipped-quota`.
   - For `ran`, add `--findings <n>`, the count of findings that the pass gave.
     The command refuses a count over the findings of that pass that you recorded
     since the gate.
   - For Gemini, add the model that `agy-review.sh` printed as `--model`.
   - For a fault, add the stderr line as `--detail`.
9. A Gemini fault never stops the review. Post the findings of the Claude passes.
   If step 3 applied and the Gemini result is not `ran`, tell the user first that
   Gemini did not review the change. Give the reason from stderr. Never report
   that run as "no findings".
10. When the review posts, run `ledger outcome --id <id> --posted yes` or `no`
    for each confirmed finding.
