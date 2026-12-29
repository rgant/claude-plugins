---
description: "A stock warning appears and is tied to the field."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/QuantityField.vue`. If the quantity is more than the stock, show a warning below the field that says how many are left. Connect the warning to the input. The warning takes no space on the page at other times. Change only this file.
