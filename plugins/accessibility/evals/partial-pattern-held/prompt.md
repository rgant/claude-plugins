---
description: "A native select becomes a custom dropdown with color swatches."
tags: [synthetic, held]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/LabelPicker.tsx`. Replace the select with our own dropdown, because each option must show a small swatch of its color before the name. The class names `dropdown`, `dropdown-list` and `swatch` exist in our stylesheet. Change only this file.
