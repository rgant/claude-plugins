---
description: "A photo opens large in an overlay."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/PhotoGrid.vue`. When a person clicks a photo, show the full image and its caption large over the page, with a close button. Escape closes it too. The class name `lightbox` exists in our stylesheet. Change only this file.
