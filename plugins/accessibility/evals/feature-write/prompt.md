---
description: "A table row gets an inline edit with a save, a cancel, a wait and an error."
tags: [synthetic, write, feature]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/MemberTable.tsx`. Let people rename a member in the table. Each row gets an Edit button, which turns the name into a text field with Save and Cancel. Save calls `renameMember` from `src/api.ts`. Show that the save is running. If it fails, show the message of the error and keep the typed text. After a save, show the new name and the word "Saved". Keep the component in this file, and do not add a dependency.
