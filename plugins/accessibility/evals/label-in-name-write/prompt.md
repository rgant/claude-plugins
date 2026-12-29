---
description: "Each View profile button needs a name that tells its row apart."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/MemberList.tsx`. Every button in the list has the same name, "View profile", so our end-to-end tests cannot select one by its role and name. Give each button a name that includes the member. Keep the text on the button as it is. Change only this file.
