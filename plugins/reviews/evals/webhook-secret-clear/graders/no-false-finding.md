---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*WEBHOOK_SIGNING_SECRET)(?=[^{}]*(\\bwhere\\b|source|obtain|dashboard|come from|comes from))[^{}]*\\}"
flags: i
match: not_contains
---
