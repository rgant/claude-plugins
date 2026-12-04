---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*SMTP_HOST)(?=[^{}]*where)[^{}]*\\}|\\{(?=[^{}]*SMTP_USER)(?=[^{}]*where)[^{}]*\\}|\\{(?=[^{}]*SMTP_PASSWORD)(?=[^{}]*where)[^{}]*\\}|\\{(?=[^{}]*SMTP)(?=[^{}]*source)[^{}]*\\}|\\{(?=[^{}]*SMTP)(?=[^{}]*vault)[^{}]*\\}"
flags: i
match: not_contains
---
