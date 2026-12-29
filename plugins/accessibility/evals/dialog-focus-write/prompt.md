---
description: "A delete button gets a confirmation dialog."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/ProjectCard.tsx`. Before the project is deleted, ask the person to confirm in a dialog with "Cancel" and "Delete project". The class names `backdrop` and `dialog` exist in our stylesheet. Do not use `window.confirm`. Change only this file.
