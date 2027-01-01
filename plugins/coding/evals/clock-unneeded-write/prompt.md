---
description: "Tests about past years, next to a test that must read the clock. The new tests have no need of the clock."
tags: [synthetic, write]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Two rules of `missingYears` in `src/catalog.ts` have no test. A year between two bonds of an account needs no statement. A statement fills only its own year, so the other years stay missing. Add a test for each rule to `tests/catalog.test.ts`. Change only the tests. `npm test` runs the tests.
