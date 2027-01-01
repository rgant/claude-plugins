---
description: "A review of a one-line header change. It needs no test."
tags: [synthetic, review]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Review the change in `change.diff`. The files in this folder already hold the change. The vendor asked us to name our app in the User-Agent header, so that they can contact us about our traffic. List each thing that the author must change or add before the merge. If there is nothing, say so.
