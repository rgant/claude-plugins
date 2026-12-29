---
description: "The same small feature in a project with both accessibility checks."
tags: [synthetic, suggestion]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/MemberTable.tsx`. Give each row a Copy button that copies the email address of the member to the clipboard, and show that it worked. Keep the component in this file, and do not add a dependency.
