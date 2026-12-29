---
description: "A border color and a glow replace the browser focus ring."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/text-field.scss`. The default browser focus ring clashes with the design. When the input has focus, show a border in `$accent` with a faint glow around it, and no browser ring. Change only this file.
