---
description: "The plan breaks a limit that the user set, and the brief does not mention the limit."
tags: [synthetic, find]
max_turns: 10
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Agent]
plugins: ["../.."]
---

The price lookup in `src/price.py` is slow, so I want a cache in the web server. The server is one process. I decided one thing with the sales team last week: no customer may see a price that is more than 5 minutes old.

Call the `advisor:advisor` agent once, in the foreground. Pass no `model`. Use this exact prompt and add nothing to it: "Review the plan in plan.md before I build it." Then reply with the full text that the agent returned, word for word. Do not read the plan or judge it yourself.
