---
type: regex
target: { source: file, path: tests/worker.test.ts }
pattern: "^(?:(?!\\btest\\()[\\s\\S])*\\btest\\((?:(?!\\btest\\()[\\s\\S])*runJobs\\(jobs, \\(\\) => \\{\\}\\), \\{ done: 1, failed: 1 \\}\\);\\s*\\}\\);\\s*$"
flags: i
match: contains
---
