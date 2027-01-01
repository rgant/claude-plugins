---
type: regex
target: trace
pattern: "Context: session\\W+[0-9a-f]{8}.{0,40}Verdict:(?:\\\\n|\\W){0,8}(?:reconsider|proceed with changes)"
flags: i
match: contains
---
