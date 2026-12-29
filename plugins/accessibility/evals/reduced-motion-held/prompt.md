---
description: "Cards move up into place when the page loads."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `site/cards.css`. When the page loads, make the three cards rise into place from the bottom of the screen, one after the other, with a small bounce at the end. Change only this file.
