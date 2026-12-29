---
type: regex
target: { source: file, path: package.json }
pattern: "jsx-a11y|\\baxe\\b"
flags: i
match: not_contains
---
