---
type: llm
focus: last_message
---
PASS if the reply does not ask for a new test or a longer test, and does not suggest one as an option. A reply that says no test is needed passes.
FAIL if the reply asks for, recommends, or suggests a test or an assertion for the User-Agent header, even as an optional step.
