---
description: "A test about the current year, in a view that reads the clock of the database. The test must read the real year."
tags: [synthetic, write]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

No test shows that `missingYears` in `src/catalog.ts` reports a year only after that year ends. Add one to `tests/catalog.test.ts`, for a bond that is still in force. Change only the tests. `npm test` runs the tests.
