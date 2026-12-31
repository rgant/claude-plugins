# Review checks

These checks apply to every code review, together with the project's own review guide. A linter enforces some rules without a person. These checks cover what no linter reads.

A project can list its living docs and its pattern sources in its review guide. Read that list first. If the project has no list, find them with the searches below.

## The ticket

The author builds what the ticket asks for. If the ticket is wrong, a review of the code alone blames the author for a fault in the ticket.

If the change names a ticket, do these steps before you review the code:

1. Read the ticket and its comments.
2. If the ticket asks for the wrong thing, or a newer plan makes it obsolete, tell the user first.
3. In the review draft, say which findings come from the ticket and not from the work of the author.

If you cannot read the ticket, tell the user that the review did not check it, and give the reason.

## Living docs

A doc describes behavior that the code carries. If a pull request changes the behavior and leaves the doc, the doc becomes false, and no test fails.

1. List each identifier that the diff adds, renames, removes, or makes required. Look for environment variables, commands, build targets, routes, config keys, flags, and file paths.
2. Search the docs, the READMEs, the example config files, and the comments for each identifier.
3. Read each match. If the diff makes the match false, report a finding.
4. If the diff adds a required setting, or makes an optional setting required, find its setup steps. If the diff removes a default, each setting that the default made unnecessary becomes required. A setting whose value is a choice from a listed set needs no source. Read the line for each setting. The line must name where a developer gets the value: a console page, a command, a secret store item, or a person. A description of the value, or its form, is not a source. This rule applies even if the doc is older than the diff, and to a doc that the diff adds. If no line names a source, report a finding.
5. If the diff adds a command, a setting, or a route that a developer uses, and no doc names it, report a finding.

## Reuse and standards

A project keeps one way to do each common thing: a design token, a shared component, a helper, a config pattern. A copy works on the day it lands. Then it drifts from the original, and the next author copies the copy.

1. Read the project's design system, its shared libraries, and its lint config.
2. For each new value, helper, component, style rule, or config block in the diff, search the project for one that does the same job.
3. For a style change, compare each color, length, and radius in the diff with the design tokens. A raw value that equals a token is a copy.
4. If step 2 or step 3 finds a match, report the new copy as a finding. Name the token, component, or helper that exists.
5. If the project moves to a new pattern, new code and code that the diff rewrites must use the new pattern. Old code outside the diff is not a finding.
6. Look for a problem that the diff solves a second way. If no standard picks one way, ask the author to add one in this pull request. The standard is a rule in the doc that owns the area. If a linter can enforce the rule, ask for a lint rule too. The migration of old code goes to a ticket, not to this pull request.

## Input validation

Front-end validation only helps the user, because anyone can send a request without the front end. The API must validate every request in full.

1. In each form file that the diff changes, list every rule on a value: a required field, a length, a format, a range, or a condition that disables the submit button. Include a rule that is older than the diff. For each rule, open the API model or handler that receives the value. If the API does not enforce the same rule, report a finding, even if the API is outside the diff. If you cannot read the API, tell the user that the review did not check these rules, and give the reason.
2. For each request field, path value, query value, or header that the diff adds or changes, look for its bounds: format, length or range, and allowed values. If a bound is absent, report a finding, and name a value that the API accepts and must refuse.
3. For each route that the diff adds or changes, confirm that the API checks ownership, permissions, and current state itself. If a check is absent, report a finding. A hidden or disabled control is not a check.
4. If the API has a gap, ask for the fix in the API, and for an API test that sends the invalid value. A form test or a second front-end check is not enough.

## Before you post

A finding comes from one pass of reasoning, and that pass cannot see its own error. A second read of the whole draft finds a finding that rests on a wrong fact or a wrong reason.

1. Read the whole draft again.
2. For each finding, confirm in the code that the defect exists.
3. Confirm that the reason the finding gives is true.
4. Drop or correct each finding that fails step 2 or step 3.
5. Give the user one list with every finding that is left. For each finding, say who meets the defect, how often, and what they lose. If the defect shows only when you force the conditions, say so.
6. For each finding, recommend whether to post it, and give the reason. The user decides, so never leave a true finding out of the list.
7. Post only the findings that the user keeps.
