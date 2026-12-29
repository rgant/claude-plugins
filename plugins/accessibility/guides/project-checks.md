# The accessibility checks of the project

Before you finish a change to the user interface of an application, find out whether the project has these two checks. Look in the manifests, the lint config, and the tests. If the lint config uses a preset or a shared config, open that too. It can turn on an accessibility linter.

- An accessibility linter that is on. An installed plugin that no config uses is off.
- An axe scan of the rendered page, in a test or a test config.

If the project has both, do not suggest a tool. If it lacks one, finish the task, then suggest a tool for it at the end of your report. Pick one that fits the stack and the tools that the project has. Say what it catches, and that the first run can report old faults. Check its current version and supported range first.

Install nothing without a yes from the user. The setup is its own change, and it goes into the command that runs the checks of the project. If you are a subagent, put the suggestion in your report for the main session.
