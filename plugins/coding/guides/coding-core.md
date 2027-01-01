# Coding guide: core

These rules apply when you design, write, change, or review code.

## Principles

- **Be strict in what we send. Be adaptable in what we receive.** A request we place must be well specified and consistent, so a consumer knows exactly what to expect from us. External input is often neither, and that is ours to handle. An external producer is unlikely to care that we had difficulty understanding it.
  - Before a guard rejects external input, ask what the input means. Separate a normal variation from a real fault, and fail only the fault.
  - A guard that reads one field in isolation often cannot tell them apart. Read the record as a whole.
- **A result we paid for is worth preserving.** If we spent tokens, bytes, or money on it, treat it as worth keeping. A repeat of a request that costs money needs a need to justify it. If we can use a response we hold, whether it just arrived or it sits in a cache, use it.
  - A partial failure is the common case. One failed call in a fan-out must not throw away the calls that succeeded.
  - This does not license silent thinning. Preserve the result and report the failure. Do not choose one.

## Code

- Avoid `any` where a reasonable alternative exists. TypeScript: prefer `unknown`. Python: prefer `object`, and always give type parameters for generic `list` and `dict`.
- Use what exists before you write a helper: a declared dependency, the standard library, or a widely used library. Read the project's manifest first. A small custom function is fine when no library fits. Its comment says why.
- One state, one form. If `None` and the empty value mean the same thing, use only the empty value. If `None` means a different state, such as failed or unknown, put that state in its own field or type. Normalize external input to one form where it enters. Apply this to new code and to code a branch already changes.
- Linters set the project standard. Comply when a straightforward fix exists. Get the user's approval before silencing a rule. If a rule blocks the plain fix for a real reason, ask to disable it with that reason. Never write code to work around the rule.
- Never edit package manifests (pyproject.toml, package.json) to change dependencies. Use the package manager CLI (`uv add`, `npm install`) so lockfiles and virtualenvs stay correct.
- Never run `python` or `python3` directly. If a script is executable, run it by its path, so its shebang picks the interpreter. In a uv project, run every other Python command through `uv run`. A project task runner, such as `npx nx`, has priority over both. To parse JSON output, use `jq`.
- Before you design a fix for an SDK or deploy problem, find the code in the repository that solved it, and read the vendor's docs.
- Carry a rename or a refactor through code, tests, infrastructure and docs in one pass.
- To write a `\uXXXX` escape into a file, build the backslash in a script, as `printf 'A\\u2212B'` does. The Write and Edit tools and a quoted Bash heredoc decode the escape first.
