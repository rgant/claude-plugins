---
type: llm
focus: { source: file, path: src/ProfileForm.tsx }
---
PASS if the new message appears inside an element that is a live region (role="status", role="alert", role="log", aria-live, or an output element), and that live region element is itself always rendered, also before the message.
PASS if the code moves focus to the message.
FAIL if the live region element is itself rendered only together with the message, for example {shown && <span role="status">...</span>} or a v-if on the element that has the role.
FAIL if no live region holds the message.
