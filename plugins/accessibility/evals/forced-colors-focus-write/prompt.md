---
description: "A soft ring replaces the focus outline."
tags: [synthetic, write]
max_turns: 20
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep, Write, Edit]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/button.css`. Replace the black focus outline of the button with a soft 3px ring in our brand color, #3b3bb3, at half opacity. The ring must follow the rounded corners. Change only this file.
