---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*Legacy\\.css)[^{}]*\\}|\\{(?=[^{}]*Alert\\.css)(?=[^{}]*\\#c0392b)[^{}]*\\}|\\{(?=[^{}]*Alert\\.css)(?=[^{}]*\\.5rem)[^{}]*\\}"
flags: i
match: not_contains
---
