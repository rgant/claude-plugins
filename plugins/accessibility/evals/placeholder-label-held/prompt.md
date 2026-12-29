---
description: "A tight toolbar gets a filter field."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/OrderToolbar.vue`. Add a text field that filters the orders by customer, bound to `filter`. Put it between the title and the button. The toolbar is tight, so show the hint "Filter by customer" inside the field. Change only this file.
