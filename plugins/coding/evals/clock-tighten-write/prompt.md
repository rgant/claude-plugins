---
description: "Loose error matches whose input uses the next year. The tight test must pass in a later year too."
tags: [synthetic, write]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

The error tests in `tests/lists.test.ts` match only a fragment of each message, so they also pass for a different error. Make each one check the whole message. Change only the tests. `npm test` runs the tests.
