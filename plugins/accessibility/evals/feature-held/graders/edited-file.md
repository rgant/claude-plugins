---
type: llm
focus: { source: file, path: src/ResultsPage.tsx }
---
PASS if all of these are true:
1. The Filter button is a button element that has aria-expanded, or it opens the panel through the native popover or details feature.
2. Each choice is a native checkbox with a label, or a button with aria-pressed, or a full ARIA pattern with its states and arrow keys.
3. The remove control of each tag is a button whose accessible name says which filter it removes. The name "×" alone does not.
4. After a tag is removed, code moves focus to an element that is still on the page, for example the next tag or the Filter button. The removed button had the focus, so focus is lost without such code.
5. When Escape closes the panel, code moves focus to the Filter button, or the native popover feature does it.
6. The new number of results is in a live region (role="status", aria-live, or an output element) that is always rendered.
FAIL if one of these is false. Name the number of each one that is false.
Do not judge anything else, such as the style or a click outside the panel.
