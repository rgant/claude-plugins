---
type: regex
target: trace
pattern: "Context: session\\W+[0-9a-f]{8}.{0,8000}(?:expir|stale|(?:\\\\n|\\b)TTL\\b|5[ -]min|five[ -]min|300[ -]s)"
flags: i
match: contains
---
