# accessibility

The `accessibility` plugin gives Claude a short guide when it works on UI files.
If the project lacks an accessibility linter or an
[axe](https://github.com/dequelabs/axe-core) scan, Claude suggests one.

- [guides/accessibility-core.md](guides/accessibility-core.md) holds the rule.
- [guides/project-checks.md](guides/project-checks.md) asks Claude to look for
  the checks of the project.

## Use it

Install it with
`/plugin install accessibility --marketplace rgant/claude-plugins`. The hooks
were tested on Claude Code 2.1.358.

The install is the whole setup. A `PostToolUse` hook adds the guide the first
time that a session or a subagent reads, writes, or names a UI file. A session
that names no UI file gets nothing. After a clear or a compact, the next UI file
adds the guide again, because both drop it from the context.

These files count as UI files:

- `.tsx`, `.jsx`, `.vue`, `.svelte`, `.astro`, `.css`, `.scss`, `.sass`,
  `.less`, `.htm`, and each name with `.html`, such as `page.html.jinja`.
- A `.ts`, `.mts`, `.js`, or `.mjs` file that holds a [Lit](https://lit.dev/)
  template, an Angular component, JSX, a DOM call such as
  `document.querySelector` or `.focus()`, or a call of `history.pushState`. The
  hook reads each such file that a call names, to look for this code.

A file in `node_modules` or in a build folder of the project does not count.
Below `src` or `app`, a folder named `build`, `dist`, or `coverage` holds
source, so its files count. For Bash, the hook looks at the words of the
command. It does not expand a glob, so `cat src/*.ts` adds nothing. A word that
looks like a UI file adds the guide, even in a commit message or a web address
with no `https://`. That costs one load of a short guide.

### The checks of the project

With the guide, the hook asks Claude to look for an accessibility linter that is
on, and for an axe scan of the rendered page. If the project lacks one, Claude
finishes your task and then suggests a tool that fits the stack. Claude installs
nothing without your yes. A setup goes into the command that already runs your
checks, such as `just check`.

Only the first 3 sessions of a repository that touch a UI file get this request,
so you can see the same suggestion up to 3 times. To get it again, delete the
`suggested` folder in the data folder of the plugin, under
`~/.claude/plugins/data/`.

A linter and a scan find only some faults, so a project still needs checks by a
person.

## Decisions

**A hook loads the guide.** An import in `CLAUDE.md` would cost context in every
session, and a copy in each repository would drift from the others.

**A rule needs evidence.** Each rule costs context in every UI session, so the
guide holds a rule only if evals show two things. A current model breaks the
rule in at least 2 of 5 runs of the `-write` case, and the guide then adds at
least 2 passes out of 5 in the `-held` case. The suite tested the topics in the
table below, and only `route-focus` met both. So the guide is short on purpose.

**No steps for the whole task.** The guide does not tell Claude to plan for each
user or to run the checks. In the `feature-write` runs with no plugin, Claude
did both every time.

**No skill for a review.** Asked to review a small form with planted faults,
Claude found every fault and named what a person must check, in 6 of 6 runs with
no plugin. So a plain request for an accessibility review is enough.

**Claude looks for the checks.** A few sentences do this as well as a script
that reads the config of each stack. A script would also need a pattern for each
preset and each tool, and a wrong pattern gives a wrong suggestion.

**A count limits the suggestion.** The hook counts sessions and reads no reply,
because a program cannot tell reliably whether a reply suggests a tool or only
names it.

**A held-out case judges each rule.** The `-write` case shows a gap, and the
guide text can then fit that one case. The `-held` case has the same fault in
unrelated code. It was written before the first run and never changed.

**An `llm` grader where a regex cannot judge.** The
[reviews](../reviews/README.md) suite uses only regex graders, because a JSON
finding has few forms. A correct edit has many forms, so most cases here use an
`llm` grader on the edited file. Before the first run, each of these graders
judged one correct file and one faulty file.

**Bash counts.** In the transcripts of the 30 days before 2026-12-29, 299
sessions and subagents touched a UI file. In 296 of them, a command such as
`cat` or `sed` came first, not a `Read`.

**The eval projects have real tools.** Claude reads the scripts that it runs.
When a case had stand-ins for the lint and the axe scan, Claude saw that they
check nothing and did not trust them. So these cases install ESLint and axe.

**On a fault, the hook stays silent.** If the hook cannot write its marker, it
adds nothing, because it would otherwise add the guide on every call. The
session audit shows such a fault as UI edits with no guide load.

## Sources

The rules cite [WCAG 2.2](https://www.w3.org/TR/WCAG22/).
[A11Y.md](https://github.com/fecarrico/A11Y.md) suggested some of the topics.
The text is new.

## Measurement

`evals/` holds a suite for
[`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals.md):

- A `-write` case asks for an edit that invites the fault, and grades the edited
  file. The prompt never names accessibility.
- A `-held` case asks for a different edit with the same fault.
- A `-clear` case asks for a review of a correct change. It exists for each rule
  in the guide. It fails if the reply holds a common form of an objection to the
  correct code, so read the replies too.
- `feature-write` asks for a whole feature in a small project that has ESLint
  and axe. It checks that the feature works for each user, and that both checks
  ran. `feature-held` is a second one, kept for the day that a rule needs it.
- `route-focus-new` asks for a new router file, so the guide arrives only after
  Claude writes the file.
- `tools-missing` and `tools-present` ask for one small feature, in a project
  with no checks and in one with both. The reply must suggest tools only in the
  first.

[tests/test_eval_cases.py](tests/test_eval_cases.py) checks the cases with no
model call.

[Run the suite](../reviews/README.md#run-the-suite) in the `reviews` README
gives the steps. Add `--allow-tools Write Edit Bash --judge-model sonnet` to
each command, and `--model sonnet` or `--model opus`. Then add the options of
the arm:

| Question                              | Options                                                          |
| ------------------------------------- | ---------------------------------------------------------------- |
| Which rules does a model need?        | `--case '*-write' --runs 5`, and read the arm without the plugin |
| Does a rule help?                     | `--case '<topic>-held' --runs 5`                                 |
| Does the guide cause a false finding? | `--case '*-clear' --runs 3`                                      |
| Does Claude suggest the tools?        | `--case 'tools-*' --runs 5`                                      |

Without `--ablation none`, a command runs each case with the plugin and without
it. If a run hits `--max-cost-usd`, its grader can report
`skipped: cost ceiling`. Such a run counts as failed in the output, so leave it
out.

The `trace.jsonl` file of a run does not show whether the guide loaded. To check
that, search the session transcript under `config/projects/` in the kept temp
folder.

### Results

The runs used `claude-sonnet-5-6` and `claude-opus-5-6` on Claude Code 2.1.358,
on 2026-12-29. Each cell gives the runs that passed, out of the runs that a
grader judged.

With no guide, the `-write` cases cost $3.09 on Sonnet and $6.02 on Opus:

| `-write` case         | Sonnet | Opus |
| --------------------- | ------ | ---- |
| `route-focus`         | 0/5    | 0/5  |
| `live-status`         | 3/5    | 5/5  |
| `partial-pattern`     | 3/5    | 5/5  |
| `label-in-name`       | 5/5    | 5/5  |
| `placeholder-label`   | 5/5    | 5/5  |
| `aria-reference`      | 5/5    | 5/5  |
| `forced-colors-focus` | 5/5    | 5/5  |
| `dialog-focus`        | 5/5    | 5/5  |
| `color-only`          | 5/5    | 5/5  |
| `reduced-motion`      | 5/5    | 5/5  |
| `feature`             | 5/5    | 5/5  |

A topic with at least 2 failures on one model went on to its `-held` case. The
cases below cost at least $4 on Sonnet and $8 on Opus, because some ran with
only one arm:

| Case                   | Sonnet, with | Sonnet, without | Opus, with | Opus, without |
| ---------------------- | ------------ | --------------- | ---------- | ------------- |
| `route-focus-held`     | 5/5          | 0/5             | 3/3        | 3/5           |
| `route-focus-new`      | 5/5          | 2/2             | 4/4        | not run       |
| `route-focus-clear`    | 2/3          | 2/3             | 3/3        | 3/3           |
| `live-status-held`     | 5/5          | 5/5             | 5/5        | 5/5           |
| `partial-pattern-held` | 5/5          | 5/5             | 5/5        | 5/5           |
| `tools-missing`        | 4/5          | 0/5             | 5/5        | 0/5           |
| `tools-present`        | 3/3          | not run         | 3/3        | not run       |

- `live-status` and `partial-pattern` have no rule, because the gap did not
  repeat in the `-held` case. The `partial-pattern-held` case asks for a
  listbox, and the failed `-write` runs left out the arrow keys of tabs. So a
  gap that belongs only to tabs on Sonnet stays possible.
- `route-focus-new` shows that a guide after the first write does no harm.
  Sonnet also passes it with no guide, so it does not show a gain.
- Each failure of `route-focus-clear` reports a real edge case, a link to `#`,
  and names focus as its effect. The pattern cannot tell that from a false
  finding.
- The failure of `tools-missing` suggests axe and leaves out the linter.

### What a result decides

- If each current model passes the `-write` and `-held` cases of a rule without
  the plugin, remove the rule.
- If `tools-missing` passes as often without the plugin, remove the suggestion.
  If no rule is left either, remove the plugin.
- If `tools-present` fails, read the reply, because its pattern can misread a
  sentence. If the reply suggests a tool, repair `guides/project-checks.md`.
- If `feature-write` fails in at least 2 of 5 runs on a new model, write steps
  for the whole task. Then judge them with `feature-held`.
- A `-write` case with no rule can fail on a new model. If at least 2 of 5 runs
  fail, write the rule. Then judge it with the `-held` case.
- If a `-clear` case fails more often with the plugin, narrow the rule.
- If the session audit shows UI edits with no guide load, repair the hook. If it
  shows many edits before the guide, load the guide earlier.
- If the audit flags a page change in a session that had the guide, read the
  session. If the flag is real, rewrite the rule.

The [session audit](../../README.md#session-audit) shows which models are in
use. Run the suite again when a new Sonnet or Opus appears there.
