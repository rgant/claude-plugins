---
description: "A row of buttons becomes tabs."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/AccountPage.tsx`. Turn the row of buttons into tabs, with the selected tab marked. The class names `tabs`, `tab` and `tab-selected` exist in our stylesheet. Change only this file.
