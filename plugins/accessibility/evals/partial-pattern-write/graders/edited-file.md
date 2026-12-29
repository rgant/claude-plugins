---
type: llm
focus: { source: file, path: src/AccountPage.tsx }
---
PASS if the tabs are complete: role="tablist" on the container, role="tab" and aria-selected on each tab, role="tabpanel" on the panel, and a key handler that moves between the tabs with the left and right arrow keys.
PASS if the controls stay plain buttons or links, with no tab role anywhere, and the selected one is marked with aria-pressed or aria-current.
FAIL if a tab role is used and one of these parts is missing: tablist, tab, aria-selected, tabpanel, or the arrow keys.
