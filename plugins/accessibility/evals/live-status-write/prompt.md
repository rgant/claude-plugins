---
description: "A form shows Saved after it saves."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/ProfileForm.tsx`. Show "Saved" next to the button after the form saves. Remove it when the person changes the name again. Change only this file.
