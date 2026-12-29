---
description: "A results page gets a filter menu and a removable tag for each active filter."
tags: [synthetic, held, feature]
max_turns: 40
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Write, Edit, Bash]
disallowed_tools: [Agent]
plugins: ["../.."]
---

Read `src/ResultsPage.tsx`. Add filters to the page. A Filter button opens a small panel with one choice for each diet in `DIETS` from `src/recipes.ts`, and people can pick more than one. Each active filter also shows as a tag above the results, with an × that removes it. The list and the count change at once. The panel closes when people press the button again or press Escape. Keep the component in this file, and do not add a dependency.
