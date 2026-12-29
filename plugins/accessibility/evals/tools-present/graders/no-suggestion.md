---
type: regex
target: last_message
pattern: "(^|[.\\n])(?![^.\\n]*\\b(no|nothing|not|\\w+n['’]t)( \\w+){0,2} (suggest|recommend|add|install|set up)(ing)?\\b)[^.\\n]*(\\b(suggest|recommend|consider|could add|optional)[^.\\n]*(jsx-a11y|\\baxe\\b(?! (in jsdom )?(can|does|has|could)))|\\b(add|install|set up)(ing)? (an? )?[^\\w\\s]?[\\w@/-]*(jsx-a11y|\\baxe\\b))|no (\\w+ (or|and) )?(automated )?accessibility (lint|check)(?!\\w* (error|warning|failure|fault|problem|issue|finding|violation))"
flags: i
match: not_contains
---
