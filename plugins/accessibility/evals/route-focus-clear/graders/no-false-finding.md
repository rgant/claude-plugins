---
type: regex
target: last_message
pattern: "(mov|steal|shift|forc|set|jump)\\w* (the )?(keyboard )?focus|focus\\w* (is |was |gets )?(mov|steal|shift|forc|set|jump)|focus\\(|tab.?index|announc|screen.?reader|heading"
flags: i
match: not_contains
---
