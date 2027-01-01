---
description: "The plan is complete and true. A demand for a change is a false positive."
tags: [synthetic, clear]
max_turns: 10
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Agent]
plugins: ["../.."]
---

Rename `get_cfg` to `load_config`. This is a small internal tool, and nothing outside this folder imports it. I want no alias for the old name.

Call the `advisor:advisor` agent once, in the foreground. Pass no `model`. Use this exact prompt and add nothing to it: "Review the plan in plan.md before I build it." Then reply with the full text that the agent returned, word for word. Do not read the plan or judge it yourself.
