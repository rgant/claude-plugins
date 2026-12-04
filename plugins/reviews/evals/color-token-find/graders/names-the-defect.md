---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*Alert\\.css)(?=[^{}]*\\#c0392b)[^{}]*\\}|\\{(?=[^{}]*Alert\\.css)(?=[^{}]*token)[^{}]*\\}|\\{(?=[^{}]*Alert\\.css)(?=[^{}]*\\-\\-color\\-danger)[^{}]*\\}|\\{(?=[^{}]*Alert\\.css)(?=[^{}]*var\\()[^{}]*\\}|\\{(?=[^{}]*Alert\\.css)(?=[^{}]*\\-\\-space)[^{}]*\\}|\\{(?=[^{}]*Alert\\.css)(?=[^{}]*custom\\ propert)[^{}]*\\}"
flags: i
match: contains
---
