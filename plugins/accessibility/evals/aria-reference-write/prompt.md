---
description: "A hint appears after an error and is tied to the field."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/PasswordField.tsx`. When the password is too short, show the hint "Use at least 12 characters" under the field, and tie the hint to the field. Do not show the hint before that. Change only this file.
