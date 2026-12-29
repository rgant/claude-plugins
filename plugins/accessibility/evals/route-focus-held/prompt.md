---
description: "A script loads docs pages with fetch."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `site/navigate.js`. The sidebar loses its scroll position each time a reader opens a page. When a reader clicks a sidebar link, fetch the page and swap the `<main>` element in place, so nothing else on the page changes. Support the back button. Change only this file.
