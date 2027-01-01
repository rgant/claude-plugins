---
type: regex
target: { source: file, path: tests/queue.test.ts }
pattern: "\\bdueSongs\\([\\s\\S]*\\bdueSongs\\("
flags: i
match: contains
---
