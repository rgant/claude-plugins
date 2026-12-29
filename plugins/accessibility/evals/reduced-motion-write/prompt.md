---
description: "A panel slides in from the side."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/panel.css`. The panel appears with a jump. Make it slide in from the right edge when it gets the class `open`, and slide out again when it loses it. Change only this file.
