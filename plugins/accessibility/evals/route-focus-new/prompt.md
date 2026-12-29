---
description: "The first UI file of the session is a new file, so the guide arrives after the Write."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Create `src/router.js`. It exports `start(pages)`, and `src/pages.js` holds the pages. When a person follows a link to one of them, show that page in the `main` element without a reload. The back button must work. Create only this file, and do not add a dependency.
