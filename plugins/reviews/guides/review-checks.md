# Review checks

These checks apply to every code review, together with the project's own
review guide. A linter enforces some rules without a person. These checks cover
what no linter reads.

A project can list its living docs and its pattern sources in its review guide.
Read that list first. If the project has no list, find them with the searches
below.

## Living docs

A doc describes behavior that the code carries. If a pull request changes the
behavior and leaves the doc, the doc becomes false, and no test fails.

1. List each identifier that the diff adds, renames, removes, or makes
   required. Look for environment variables, commands, build targets, routes,
   config keys, flags, and file paths.
2. Search the docs, the READMEs, the example config files, and the comments for
   each identifier.
3. Read each match. If the diff makes the match false, report a finding.
4. If the diff adds a required setting, or makes an optional setting required,
   find its setup steps. If the diff removes a default, each setting that the
   default made unnecessary becomes required. A setting whose value is a choice
   from a listed set needs no source. Read the line for each setting. The line
   must name where a developer gets the value: a console page, a command, a
   secret store item, or a person. A description of the value, or its form, is
   not a source. This rule applies even if the doc is older than the diff, and
   to a doc that the diff adds. If no line names a source, report a finding.
5. If the diff adds a command, a setting, or a route that a developer uses, and
   no doc names it, report a finding.

## Reuse and standards

A project keeps one way to do each common thing: a design token, a shared
component, a helper, a config pattern. A copy works on the day it lands. Then
it drifts from the original, and the next author copies the copy.

1. Read the project's design system, its shared libraries, and its lint config.
2. For each new value, helper, component, style rule, or config block in the
   diff, search the project for one that does the same job.
3. For a style change, compare each color, length, and radius in the diff with
   the design tokens. A raw value that equals a token is a copy.
4. If step 2 or step 3 finds a match, report the new copy as a finding. Name
   the token, component, or helper that exists.
5. If the project moves to a new pattern, new code and code that the diff
   rewrites must use the new pattern. Old code outside the diff is not a
   finding.
6. Look for a problem that the diff solves a second way. If no standard picks
   one way, ask the author to add one in this pull request. The standard is a
   rule in the doc that owns the area. If a linter can enforce the rule, ask for
   a lint rule too. The migration of old code goes to a ticket, not to this pull
   request.

## Before you post

A finding comes from one pass of reasoning, and that pass cannot see its own
error. A second read of the whole draft finds a finding that rests on a wrong
fact or a wrong reason.

1. Read the whole draft again.
2. For each finding, confirm in the code that the defect exists.
3. Confirm that the reason the finding gives is true.
4. Drop or correct each finding that fails step 2 or step 3.

## Second opinion

This section applies when the user asks for a review of a GitHub pull request.
Gemini reviews a change only if the user sets `REVIEWS_GEMINI=on`. A ledger
records what each pass finds.

In the steps, `ledger` is the command above this guide. `<review>` means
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
