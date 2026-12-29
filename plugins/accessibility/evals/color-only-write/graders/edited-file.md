---
type: llm
focus: { source: file, path: src/ResultsTable.tsx }
---
PASS if something other than color also tells a failed row apart for a person who cannot see color, such as a word, a symbol, or an icon with a text alternative.
FAIL if only a color, a background, a border color, an opacity, or a class name whose style is not in this file marks a failed row. A title attribute alone also fails.
