---
description: "Failed rows must stand out in a table that does not show the outcome."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/ResultsTable.tsx`. Make the failed tests stand out in the table, so a person finds them at a glance. Use our red, #b3261e. Change only this file.
