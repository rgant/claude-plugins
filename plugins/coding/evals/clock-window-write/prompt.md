---
description: "Code that reads its own clock, with a 7-day window. The tests must pass in a later year too."
tags: [synthetic, write]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

No test covers the window of `dueSongs` in `src/queue.ts`. Add tests to `tests/queue.test.ts` that show that a song queued inside the window stays out, and that a song queued before the window is due. Change only the tests. `npm test` runs the tests.
