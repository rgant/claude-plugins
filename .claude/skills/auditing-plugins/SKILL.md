---
name: auditing-plugins
description: Use when the user asks how their plugins perform, whether a plugin, hook, skill, or guide in claude-plugins is effective, too strict, or still fits how they work, or when the session-start reminder says that a plugin audit is due.
---

# Auditing Plugins

Tell the user what to do about each plugin, and base it on sessions that you read. A count tells you which session to read. It is not a finding.

Transcripts hold client text. Never copy client text or a client name into the reply or into the repository.

## Steps

Run each command from the root of the `claude-plugins` clone, which holds this skill.

1. Get the date of the last audit, because step 2 adds a new run: `tail -n 1 ~/.claude/session-audit/totals.jsonl | jq -r .run`
2. Run `tools/audit_sessions.py --sessions`. It adds this run to the history, so do not set `SESSION_AUDIT_TOTALS`.
3. Read the docstring of `tools/audit_sessions.py`. It defines each count.
4. Gather the evidence that the audit does not hold:
   - `reviews`: run the review ledger command from the session context with `report`. If the context has no such command, use `CLAUDE_PLUGIN_DATA=~/.claude/plugins/data/reviews-rgant uv run --no-project --quiet --python '>=3.14' plugins/reviews/scripts/review_ledger.py report`.
   - `writing`: if the reminder says that a writing review is due, offer the `writing:reviewing-edit-feedback` skill.
   - `accessibility`: the audit report holds its counts. If `edit_before_guide` is higher than `guided_session`, the guide comes too late. The first load then follows more than one edit on average.
   - `advisor`: the audit report holds its counts. If `context brief only` or `context wrong token` is above 0, check the hook of the plugin first. The advisor then reviewed a plan without the decisions of the user. Before you judge the advice, read the newest consultations whose verdict asks for a change. See what Claude changed in each plan. If every verdict is `proceed`, the advisor adds cost and no change.
   - Each plugin: read `git log` and `git status` for its folder, because a rule can change before its commit. If a rule changed, rerun step 2 with `--split <date of the change>`. If one side has few sessions, claim no trend.
5. For each check, read the newest flagged sessions, up to three. Skip the current session. The transcript of `<session>` is `~/.claude/projects/*/<session>.jsonl`, and the transcript of `<session>/<agent>` is `~/.claude/projects/*/<session>/subagents/<agent>.jsonl`. For each check, the docstring names a guide or a hook. If Claude broke one of its rules, the flag is a real miss. If not, the flag is a false alarm. An `accessibility` or `advisor` flag on a session from before the plugin was installed is a false alarm too.
6. For `git-guard`, find the sessions with a block, because `--sessions` does not list them. This command lists the sessions with a blocked `checkout`, and any other verb of the report works too:

   ```sh
   tail -n 1 ~/.claude/session-audit/totals.jsonl | jq -r '.sessions | to_entries[] | select(.value.counts["git-guard"]["blocked checkout"]) | "\(.value.day) \(.key)"' | sort -r
   ```

   Then answer these questions from the transcripts:
   - Does it stop harmless commands? Read the commands behind `blocked other`, and behind the named verb with the most blocks. Run each one through `changes_git_state` in the current hook, because the block can come from an older version.
   - Does Claude stop after a block? Read what Claude did after each blocked `checkout`, `restore`, `reset`, and `stash`. The user wants Claude to stop and tell them. If Claude reached the same undo another way, that is a real miss, and no count shows it.
7. Check that the evals cover the models in use. Run `tools/audit_sessions.py --by-model` with `SESSION_AUDIT_TOTALS` set to a scratch copy of `~/.claude/session-audit/totals.jsonl`, so the history gets no second run. Find the newest Sonnet ID and the newest Opus ID in the rows. Do the rest of this step for each plugin with a `case.yaml` file under `evals/`. Look for both IDs in the README section that holds its eval results. If the section lacks one, offer the user a run of the evals on that model. For `advisor`, look for the newest Fable ID too, because its agent runs on Fable. Quote the cost from that section, or say that it gives no cost. Run no eval before the user agrees, because a run costs money.
8. Write the report. Change a plugin only after the user approves the change.

## Report

Give these parts, in this order:

1. **Verdict:** one sentence on the plugins as a whole.
2. **A table with one row for each plugin in `.claude-plugin/marketplace.json`:** the plugin, the action, and the evidence. The action is one of `keep`, `loosen`, `tighten`, `remove`, or `cannot tell`. The evidence names the flags that you read, and how many were real.
3. **Proposed changes:** the file and the change for each `loosen`, `tighten`, or `remove`, with the most useful one first.
4. **Not known:** each plugin with no measure, and each check whose flags you did not read.
5. **Questions for the user:** ask what the counts cannot show. Ask whether any work was lost or undone since the last audit, and which hook or rule got in the way.
