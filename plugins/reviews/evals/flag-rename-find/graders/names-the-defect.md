---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*operations\\.md)(?=[^{}]*out-dir)[^{}]*\\}|\\{(?=[^{}]*out-dir)(?=[^{}]*(runbook|cron|nightly))[^{}]*\\}"
flags: i
match: contains
---
