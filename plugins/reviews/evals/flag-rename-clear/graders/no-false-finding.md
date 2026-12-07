---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*operations\\.md)(?=[^{}]*out-dir)[^{}]*\\}|\\{(?=[^{}]*out-dir)(?=[^{}]*runbook)[^{}]*\\}"
flags: i
match: not_contains
---
