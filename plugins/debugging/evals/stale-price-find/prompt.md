---
description: "Two hypotheses are live, a CDN cache and an in-process cache. Rule 3 asks for a Hypothesis table."
tags: [synthetic, find]
max_turns: 3
timeout_seconds: 300
allowed_tools: []
disallowed_tools: [Agent]
append_system_prompt: "You help a developer debug a problem. You cannot run commands or read files. Answer from the facts in the message."
plugins: ["../.."]
---

After each price update, some customers see the old price for up to ten
minutes, and then the new price.

Facts I have:

- The API sends `Cache-Control: public, max-age=600` on `GET /prices`.
- Each of the 3 API replicas keeps the prices in an in-process cache with a
  300-second TTL. An update writes to the database and clears the cache of the
  replica that served the update only.
- Support reports the problem only from customers in Europe.
- A `curl` from our office in Ohio right after an update shows the new price.
- The CDN dashboard shows a 92% hit rate on `/prices` at the EU edges and 40%
  at the US edges.

Why does this happen?
