# Tests

These rules apply when you write, change, or review a test. The sections for Python and TypeScript apply the rules above them to one language.

- Test doubles, in preference order: no double > fake > stub > spy > mock. Assert on behavior and state, not on call sequences. Mock only boundaries you do not own. If a test needs three or more doubles, refactor the production code first.
  - A double must match the names, signatures, and return types of the real thing. If you change either one, compare them and fix each drift in the double. Never cast, silence, or loosen a type to pass a double, because that hides drift. In a review, report each such place, an existing one too, with the drifted signature as the cause.
- Do not assert a config value against a copy of itself. If a config gap can recur, fix the structure. A test that compares two real sources is fine, such as a config file against the code constant that reads it.
- Write each expected value as a literal from a requirement, a docstring, a spec, or a hand calculation. A value that comes from the code, or from a copy of its logic, passes when the code is wrong. If the code is the only source, say so in a comment. An error message that our own code writes needs no comment. A snapshot or replay test needs none if its docstring says that it records the current output.
- Do not let the result of a test depend on the real date or time. A test that reads the clock can pass today and fail at a new year, a month end, or midnight UTC.
  - If the code accepts the current time, pass a fixed time. If it reads the clock itself, use a fixed date that always stays on the same side of the comparison. An example is 2099 for a future date.
  - If no fixed date stays on one side, such as in a 7-day window, set a fake clock. If the test cannot set the clock, such as the clock of a database server, calculate the input and the expected value from one reading. Say why in a comment.
  - To check a new timestamp, read the clock before and after the call, and assert that the timestamp is between the two.
- If a test checks each item that a search finds, such as each file that a glob matches, first assert that the search found what you expect. A loop over an empty result checks nothing and passes, so a renamed folder or a wrong pattern turns the test off. If you know the items, compare their names. If not, assert that the result is not empty.
- An error test must fail on a different error of the same type, and on a wrong value in the message.
  - For an exception or a printed error line, match from the start of the message. Match all of a short message. For a long one, stop after the fault and each value that matters.
  - Leave out advice, background, a list copied from a constant, and text that a library writes, unless the test is about it. Keep an ending that states the condition of the data, such as "No row changed.".
  - Elsewhere, such as in an HTTP response, match the part that only this error contains, with each value that matters. If no such part exists, match the whole message.
  - A test of one property, such as a secret that must not appear, can check only that property. Do not lengthen a fragment that is already sufficient.
- Judge lost coverage by whole-suite fault detection, not by the line coverage of one file. Before you recommend a test for a path, inject a fault there and run the whole suite. If another test catches the fault, no new test is needed.
- A fault that no test catches is not enough reason for a test. First name a realistic accident: a change made for another purpose that would break this behavior, and that a reviewer could miss in the diff. Make sure that the test catches that accident.
  - When you recommend or add a test, state the accident in one sentence. Name the change and what it breaks. "A refactor could break this" is not an accident.
  - If the only answer is that someone removes or reverts the code, write no test. The diff shows that change to the reviewer, and its author would remove the test too. If the reason for the code is not clear, write a comment. This rule overrides the superpowers `test-driven-development` skill.
  - Logic still needs a test: branches, calculations, input validation, permissions, and data safety. A bug that already happened in logic is a realistic accident.
- After you change a value that a test asserts, search the repository for the replaced value. Name each suite that ran.

## Python

- Give each mock of a third-party SDK a spec, because a mock without one accepts any call: `patch(target, autospec=True)`. To put in a fake function, add `side_effect=fake`.
- Give each `pytest.raises` a raw-string `match=` that starts with `^`, and ends with `$` for a whole message. For a message in a variable, use `f"^{re.escape(message)}$"`. The pattern must include a note from `add_note()`. For a multi-line message from a dependency, match the first line with `(?m)\A` and `$`, and assert the structured fields.
- If the code must pass an error through unchanged, use `check=lambda raised: raised is error`. If you cannot predict the whole message, use `check=` on the part that you can predict.
- Request a fixture that a test needs only for its side effect with `@pytest.mark.usefixtures` or a module `pytestmark`, not with an unused parameter.

## TypeScript

- In React, use MSW for an API call, a real provider over a mocked context, and `vi.fn()` for a callback prop.
- In Vitest, use `toThrow(/^message$/u)`, without the `$` for a long message. `toThrow()` passes for any error, and `toThrow("text")` matches a substring.
