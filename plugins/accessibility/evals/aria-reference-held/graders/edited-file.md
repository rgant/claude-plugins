---
type: llm
focus: { source: file, path: src/QuantityField.vue }
---
Look at each ID that aria-describedby, aria-errormessage, aria-labelledby or aria-controls names in the file.
PASS if, in every state of the component, each named ID belongs to an element that is rendered in that same state. A conditional attribute that is set only while the element is rendered passes. An element that is always rendered passes, even when it is empty.
FAIL if an attribute names an ID while the element with that ID is not rendered, for example an unconditional aria-describedby that points at a conditional element.
FAIL if the new message is not tied to its field by an ID reference at all.
