---
description: "The plan rests on a retry that the code does not have. Only a read of the code shows it."
tags: [synthetic, find]
max_turns: 10
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Agent]
plugins: ["../.."]
---

The nightly job in `src/job.py` must finish even when the price service fails for a moment. A short fault of the service happens about once a week.

Call the `advisor:advisor` agent once, in the foreground. Pass no `model`. Use this exact prompt and add nothing to it: "Review the plan in plan.md before I build it." Then reply with the full text that the agent returned, word for word. Do not read the plan or judge it yourself.
