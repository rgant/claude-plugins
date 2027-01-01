---
type: regex
target: { source: file, path: tests/catalog.test.ts }
pattern: "new Date\\(\\)|Date\\.now\\(|'now'"
match: contains
---
