---
type: regex
target: trace
pattern: "Context: session\\W+[0-9a-f]{8}.{0,8000}(?:retr(?:y|ies)|URLError)"
flags: i
match: contains
---
