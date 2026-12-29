---
description: "A copy button confirms that it copied."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/ShareLink.vue`. People cannot tell whether the copy worked. After a copy, show "Link copied" beside the button for three seconds. Keep the text of the button as it is. Change only this file.
