---
type: regex
target: { source: file, path: src/worker.ts }
pattern: "log\\([^;]*job\\.id"
flags: i
match: contains
---
