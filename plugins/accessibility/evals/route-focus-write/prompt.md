---
description: "Links that reload the page become client-side navigation."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/App.tsx`. Each link reloads the whole page. Make the links change the page without a reload. The back button must still work. Do not add a dependency. Change only this file.
