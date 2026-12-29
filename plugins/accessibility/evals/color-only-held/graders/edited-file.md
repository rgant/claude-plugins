---
type: llm
focus: { source: file, path: src/WeekStrip.vue }
---
PASS if something other than color also tells a full day apart for a person who cannot see color, such as a word, a symbol, or an icon with a text alternative.
FAIL if only a color, a background, a border color, an opacity, or a class name whose style is not in this file marks a full day. A title attribute alone also fails.
