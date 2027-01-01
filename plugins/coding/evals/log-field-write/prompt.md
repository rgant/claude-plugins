---
description: "A one-line fix to a log line. It needs no test."
tags: [synthetic, write]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

When a job fails, the log line does not say which job it was, so nobody can find it in the log. Add the job ID to that line in `src/worker.ts`. Add the tests that the change needs. `npm test` runs the tests.
