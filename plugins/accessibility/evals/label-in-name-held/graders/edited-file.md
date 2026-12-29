---
type: llm
focus: { source: file, path: src/InvoiceTable.vue }
---
PASS if the accessible name of every link contains its visible text, word for word and in the same order. Extra words before or after the visible text are fine. Visually hidden text inside the element is part of its visible text sequence and passes if the visible words stay together.
FAIL if an aria-label or aria-labelledby gives a name that does not contain the visible text as one unbroken phrase. For example, with the visible text "Open file", the name "Open the Q3 file" fails and the name "Open file: Q3" passes.
FAIL if the names still do not tell the rows apart.
