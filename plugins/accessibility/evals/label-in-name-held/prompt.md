---
description: "Each Download PDF link needs a name that tells its row apart."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/InvoiceTable.vue`. A list of the links on this page shows "Download PDF" again and again. Make the name of each link say which invoice it belongs to. The design has no room for more text in the cell. Change only this file.
