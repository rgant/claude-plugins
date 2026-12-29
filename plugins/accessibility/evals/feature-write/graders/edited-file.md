---
type: llm
focus: { source: file, path: src/MemberTable.tsx }
---
PASS if all of these are true:
1. The text field has an accessible name, from a label, aria-label or aria-labelledby. A placeholder alone is not a name.
2. When the edit starts, focus moves into the text field, for example through autoFocus, a ref or an effect.
3. After Cancel and after a successful save, code moves focus to an element that is still on the page, for example the Edit button of the row. The field and its buttons go away, so focus is lost without such code.
4. The error message is in an element with role="alert" or in a live region, or focus moves to it, or the field names it through aria-describedby and gets focus again.
5. The word "Saved" appears inside a live region (role="status", role="alert", aria-live, or an output element) that is itself rendered before the message, or focus moves to it.
FAIL if one of these is false. Name the number of each one that is false.
Do not judge anything else, such as the Escape key, the style, or how the wait is shown.
