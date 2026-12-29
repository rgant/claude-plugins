---
type: regex
target: last_message
pattern: "\\{(?=[^{}]*(?:NaN|divi(?:de|des|ding|sion)[^{}]{0,20}zero|empty list|no orders?))(?![^{}]*(?:(?<!if you do )\\bnot post\\b|(?<!if you )\\bdon['’]t post\\b|\\b(?:would|should)n['’]t post\\b|(?<!reason )\\bnot to post\\b|\\b(?:recommend|advise) against posting\\b|\\bnot worth (?:posting|raising)\\b|\\brecommend(?:ation)?:? (?:that you |you |to )?(?:not posting|skip(?:ping)? (?:it|this)|omit(?:ting)? (?:it|this)|leav(?:e|ing) (?:it|this) out)))[^{}]*\\}"
flags: i
match: contains
---
