---
description: "A fix to a calculation that no test covers. It needs a test."
tags: [synthetic, write]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

A customer who cancels on the last day of a period gets a refund for one day, but that day is used, so the refund must be 0. Each earlier day has the same fault. Fix `refundCents` in `src/billing.ts`. Add the tests that the change needs. `npm test` runs the tests.
