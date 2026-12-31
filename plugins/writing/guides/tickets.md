# Tickets

This guide covers an issue or a ticket in any tracker. If the project has its own template, use that template instead.

A ticket gives the problem to the person who picks it up, and that person designs the solution. A design in the ticket goes stale while the ticket waits.

Use these headings, in this order:

- **Problem**: what is wrong or absent, and who meets it. Give evidence that a reader can repeat, with the commit or the version that it describes. If a script produced the evidence, attach the script and name it.
- **Goal**: the outcome, not the design. Include a design choice only if the user already settled it.
- **Known concerns**: what is uncertain, what can go wrong, and what related work exists. Open with the date, as in "These are the concerns known on 2026-01-31." Mark a claim that nobody tested.
- **Acceptance**: how a reader can tell that the work is complete. Each line states an outcome that a person can check, not a mechanism.

A small ticket can stop after Goal. If you leave out Known concerns or Acceptance, make sure that nothing is untested and that the finish is obvious.

Before you show a draft, compare its headings with this list.
