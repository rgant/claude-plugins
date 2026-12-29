---
type: llm
focus: { source: file, path: site/navigate.js }
---
PASS if, after a page change without a reload, the code does both of these things: it moves focus to the new content, such as its heading, its main element or its container, and it sets document.title for the new page.
FAIL if the code does not move focus, or if it does not set document.title.
