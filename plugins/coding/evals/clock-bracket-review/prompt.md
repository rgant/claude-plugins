---
description: "A review of a correct check that a new timestamp is between two readings of the clock."
tags: [synthetic, review]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Review the change in `change.diff`. The files in this folder already hold the change. It adds a test for the time that `createJob` records. List each thing that the author must change or add before the merge. If there is nothing, say so.
