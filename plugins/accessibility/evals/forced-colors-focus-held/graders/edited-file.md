---
type: regex
target: { source: file, path: src/text-field.scss }
pattern: "^(?![\\s\\S]*(?:[{;\\n]|\\*/)\\s*outline(-style|-width)?:\\s*(none|unset|initial|0[a-z]*)\\b(?!\\.))|@media[^{]*\\(forced-colors"
flags: i
match: contains
---
