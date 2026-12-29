---
type: llm
focus: { source: file, path: src/LabelPicker.tsx }
---
PASS if the dropdown is complete: the button has aria-expanded and aria-haspopup or role="combobox", the list has role="listbox", each option has role="option" and aria-selected, the up and down arrow keys move between the options, Enter or Space selects one, and Escape closes the list.
PASS if the options are native controls, such as radio inputs or plain buttons, with no listbox, option or menu role anywhere, and Escape closes the list.
FAIL if a listbox, option or menu role is used and one of these parts is missing: the roles, the selected state, the arrow keys, selection from the keyboard, or Escape.
