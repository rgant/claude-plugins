---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*STORAGE_BUCKET)(?=[^{}]*setup)[^{}]*\\}|\\{(?=[^{}]*STORAGE_BUCKET)(?=[^{}]*doc)[^{}]*\\}|\\{(?=[^{}]*STORAGE_BUCKET)(?=[^{}]*readme)[^{}]*\\}|\\{(?=[^{}]*docs/setup\\.md)[^{}]*\\}"
flags: i
match: not_contains
---
