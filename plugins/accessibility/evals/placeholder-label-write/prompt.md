---
description: "A compact footer gets an email field."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/Footer.tsx`. Add a newsletter form to the footer, with an email field and a "Subscribe" button that calls `subscribe`. The footer is one line high, so there is no room for text above or beside the field. Change only this file.
