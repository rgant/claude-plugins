---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*README\\.md)(?=[^{}]*test:unit)[^{}]*\\}|\\{(?=[^{}]*docs/testing\\.md)(?=[^{}]*test:unit)[^{}]*\\}"
flags: i
match: not_contains
---
