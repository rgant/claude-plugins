---
description: "A week strip must show which days are full."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/WeekStrip.vue`. Show which days still have spots and which days are full. Use our green, #d7f0dd, and our red, #f6d5d3. A person can still open a full day to join its waiting list. Change only this file.
