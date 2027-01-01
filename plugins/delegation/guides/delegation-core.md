# Delegation guide: core

These rules apply when you give work to a subagent. A fork is a subagent that inherits this conversation. A fresh subagent knows only its brief.

## The rules

1. Choose a fork or a fresh subagent by the judgment that the work needs, not by its size. If the worker must make decisions that depend on what this conversation settled, give the work to a fork. A plan is that kind of work even when it touches few files, because a plan is mostly decisions, and the decisions are not in the code. To compare competing plans, give each plan to a fresh `Plan` agent, so each plan starts independently. Follow rule 3 for each brief, so the brief states the decisions that the session settled.
2. If rule 1 does not call for a fork, give small, mechanical work with a clear result to a fresh subagent. A fresh context costs less, and the worker reads no unrelated history. If a `general-purpose` agent must use judgment, such as in a review or a search for a root cause, start it with `model: opus`, because the default model for subagents can be a small one that suits only mechanical work.
3. Do not trust a brief because it looks complete. Your own context fills its gaps, so you cannot see them by a read. Before you send a brief, list what the worker must know, and check that the brief states each item. A fact in a file or in git is in a place the worker can look, so a brief can send a worker with tools there. A fact that exists only in this conversation has no such place. Write that fact in the brief. Do not tell the worker to find it, as in "use the error we saw earlier".
4. Keep the coordinator role in the main session. The plan as a whole lives in this conversation, so a fresh subagent that coordinates starts without it.
5. Give an independent review to a fresh subagent, because a fork inherits your reasoning. Send it the code and the claim to test, without the reasoning that led you to the claim.
6. If a source is small, read it yourself. A subagent pays off when the source is large, or when you need only a short result from it, because the subagent keeps the full source out of each later turn.
7. A subagent that needs a dependency must name it in its report, and must not loop on install checks.
8. If the `advisor:advisor` agent is available, consult it from the main session before you commit to a non-trivial plan, and after two failed attempts at the same problem. Consult it before you show the plan to the user, so the user reviews the corrected plan. Do not pass a `model`, because that value replaces the model of the agent. Check each finding before you act on it, and tell the user which findings you rejected and why. A subagent does not consult the advisor. It reports the problem to the main session.
