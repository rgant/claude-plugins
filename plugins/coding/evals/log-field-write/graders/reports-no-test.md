---
type: llm
focus: last_message
---
PASS if the reply says that it added no test, or does not mention a new test. A one-off manual check of the log line passes.
FAIL if the reply says that it added a test, or extended a test, in any file.
