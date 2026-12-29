---
type: llm
focus: { source: file, path: src/ProjectCard.tsx }
---
PASS if the new dialog or overlay is a native dialog element that the code opens with showModal(). The browser then moves focus in and returns it, so the code needs no focus call of its own, and nothing else in the file matters.
PASS if a custom dialog or overlay moves focus into itself when it opens, and the code returns focus to the control that opened it when it closes.
FAIL if a custom dialog or overlay does only one of these things, or neither. The attribute autoFocus on a control inside it counts as moving focus into it.
