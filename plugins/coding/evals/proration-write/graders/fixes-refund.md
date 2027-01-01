---
type: regex
target: { source: file, path: src/billing.ts }
pattern: "daysInPeriod\\s*-\\s*day\\s*[;)]"
flags: i
match: contains
---
