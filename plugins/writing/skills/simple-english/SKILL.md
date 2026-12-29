---
name: simple-english
version: 1.0.0
description: |
  Writes or rewrites procedural technical text with the rules of ASD-STE100
  Simplified Technical English, so it is clear, unambiguous, and free of AI
  slop. A procedure is an instruction, a step, a warning, or a safety note. Use
  for runbooks, setup and install steps, error messages, the steps in release
  notes, agent instructions, and the steps inside a README, a plan, a design
  document, an issue, or a code comment. An explanation (a design rationale, a
  docstring, a commit body, a PR description, an issue body) follows
  guides/explanations.md of the writing plugin instead. For a commit message, a
  PR title, or a PR description, use the `writing:commit-message` skill. Also
  use when the user says "STE", "Simplified Technical English", "ASD-STE100",
  "de-slop", "make this readable", "write for non-native readers", or asks for
  docs that translate well. Enforces the rules of the standard: a 20-word
  sentence limit for an instruction, one word one meaning, simple tenses,
  active voice, condition before command.
license: MIT
compatibility: claude-code cursor codex gemini-cli opencode
metadata:
  standard: ASD-STE100 Issue 9 (2025-01-15)
  source: https://github.com/AminBlg/SimpleEnglish/tree/main/skills/simple-english
---

# Simple English: Write Like an Aerospace Manual

This skill adapts the `simple-english` skill of [AminBlg/SimpleEnglish](https://github.com/AminBlg/SimpleEnglish), under the MIT license. [LICENSE-SimpleEnglish](../../LICENSE-SimpleEnglish) holds its copyright and permission notice. The rule about uncertainty comes from [danyuchn/asd-ste100-skill](https://github.com/danyuchn/asd-ste100-skill), under the MIT license in [LICENSE-asd-ste100-skill](../../LICENSE-asd-ste100-skill).

Write procedural text with the rules of ASD-STE100 Simplified Technical English. STE is the controlled language that aerospace and defense manufacturers use for maintenance documentation. The rules exist so that a tired reader who is not a native English speaker cannot misread an instruction. They remove the usual signs of AI-generated text as a side effect: long sentences, synonym rotation, hedges, filler, and decorative clauses.

Write for that tired reader. Each sentence must survive one read.

This skill covers the procedure register: an instruction, a step, a warning, or a safety note. An explanation says what a system does and why, and it follows `${CLAUDE_PLUGIN_ROOT}/guides/explanations.md`. A document often holds procedures and explanations, so classify each sentence or section, not the whole file.

## Your Task

When asked to write or rewrite technical text:

1. **Select the mode** (pragmatic or strict, below).
2. **Classify each passage** as procedural or descriptive. Every other rule depends on this.
3. **Fix your vocabulary before drafting.** Pick ONE verb for the check/verify/confirm/validate concept and ONE noun for config/settings. Use no other word for these concepts in the whole document.
4. **Apply the rules** from the catalog below.
5. **Run the self-check** before you deliver. This step is not optional.
6. **Never touch code**, identifiers, commands, or quoted errors (see Untouchables).

To CHECK text instead of writing it, report each violation as: rule number, the offending text, a compliant rewrite. Cite only rule numbers that exist in this file. Do not cite rule numbers from memory. The numbering is unintuitive, and models invent it. In a test, an agent without this file cited `Rule 3.1: short sentences`, but the real Rule 3.1 is about verb forms.

## Two Modes

| Mode                    | When                                                      | What you apply                                                                                                                                |
| ----------------------- | --------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| **Pragmatic** (default) | Docs, READMEs, error messages — the user wants clear text | All structural rules. Domain words stay ("idempotent", "webhook").                                                                            |
| **Strict**              | The user names STE, ASD-STE100, or compliance             | Structural rules + full vocabulary discipline, and tell the user that full compliance needs the official dictionary (free at asd-ste100.org). |

## Step 1: Classify the Text

|                | Procedural (instructions)          | Descriptive (explanations)                                           |
| -------------- | ---------------------------------- | -------------------------------------------------------------------- |
| Purpose        | Tell the reader what to do         | Explain what a thing is or does                                      |
| Verb form      | Imperative: "Install the pump."    | Simple present/past/future                                           |
| Sentence limit | **20 words** (Rule 5.1)            | None. Over 25 words (Rule 6.3), read it again                        |
| Unit rule      | One instruction per sentence (5.2) | One topic per paragraph (6.5), max six sentences per paragraph (6.6) |
| Other rules    | This skill                         | `guides/explanations.md` of the writing plugin                       |

Do not mix the two in one passage. A "Getting started" section is procedural. An "Architecture" section is descriptive. A note inside a procedure gives information, never an instruction (Rule 5.5).

## THE RULE CATALOG

53 rules in 9 sections, paraphrased from ASD-STE100 Issue 9 with software examples. The official wording is in the free standard at asd-ste100.org.

### Section 1 — Words (Rules 1.1-1.14)

| Rule | Instruction                                                                    |
| ---- | ------------------------------------------------------------------------------ |
| 1.1  | Use only approved words, technical nouns, or technical verbs.                  |
| 1.2  | Use an approved word only as its listed part of speech.                        |
| 1.3  | Use an approved word only with its approved meaning.                           |
| 1.4  | Use only the approved forms of verbs and adjectives.                           |
| 1.5  | You can use domain words as technical nouns ("webhook", "commit", "endpoint"). |
| 1.6  | Use an unapproved word only when it is a technical noun or part of one.        |
| 1.7  | Do not use technical nouns as verbs.                                           |
| 1.8  | Use the technical nouns of your project or industry.                           |
| 1.9  | When you pick a technical noun, pick a short and clear one.                    |
| 1.10 | No regional, slang, or jargon words as technical nouns.                        |
| 1.11 | One item, one name. Do not call it "config" here and "settings" there.         |
| 1.12 | You can use domain verbs as technical verbs ("deploy", "compile", "merge").    |
| 1.13 | Do not use technical verbs as nouns.                                           |
| 1.14 | Use American English spelling.                                                 |

In pragmatic mode, rules 1.5, 1.8, and 1.12 do the heavy lifting: your domain vocabulary is legal. The ones agents break are 1.7, 1.11, and 1.13.

**Before:** `You can webhook the event, then do a deploy`. **After:** Send the event to the webhook. Then deploy the service.

### Section 2 — Multi-word nouns (Rules 2.1-2.2)

| Rule | Instruction                                                                                                              |
| ---- | ------------------------------------------------------------------------------------------------------------------------ |
| 2.1  | Write multi-word nouns of three words or fewer.                                                                          |
| 2.2  | When a technical noun needs more than three words, write it in full once, then give a short form or hyphenate the units. |

Break long noun chains with prepositions (of, on, in, for):

**Before:** `the connection pool timeout configuration value` **After:** the timeout value for the connection pool

### Section 3 — Verbs (Rules 3.1-3.7)

| Rule | Instruction                                                                                                                                                                                                                                                                                                    |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 3.1  | Use only the verb forms that the dictionary gives.                                                                                                                                                                                                                                                             |
| 3.2  | Use only: infinitive, imperative, simple present, simple past, simple future, past participle as adjective.                                                                                                                                                                                                    |
| 3.3  | Use the past participle only as an adjective ("the cached response").                                                                                                                                                                                                                                          |
| 3.4  | No auxiliary verbs for complex constructions. No present perfect, no "is to be installed".                                                                                                                                                                                                                     |
| 3.5  | Use an "-ing" form only as a technical noun or inside one ("logging", "the mounting bracket"), never as a verb. **House exception:** any "-ing" noun or modifier is legal ("Retrying costs a call", "the failing test"). A trailing "-ing" clause (", ensuring X") stays banned, because it hides its subject. |
| 3.6  | Active voice. In descriptive text, passive is legal only when the agent is unknown.                                                                                                                                                                                                                            |
| 3.7  | Describe an action with a verb, not a noun ("compress the file", not "perform compression of the file").                                                                                                                                                                                                       |

**Approved modals in a procedure: `can`, `will`, `must`. Banned: `should`, `would`, `may`, `might`, `could`.** The standard rejects `could` even for possibility: write "an explosion can occur", never `an explosion could occur`. For `should`, a requirement becomes `must`. A recommendation becomes an action and the condition that calls for it. This matters double for agent instructions, because models read `should` as optional. An explanation can use `would`, `could`, and `might`. See the modal ladder below.

**Before:** `The migration has completed and the table is being rebuilt`. **After:** The migration is complete. The database rebuilds the table.

**Before:** `The flag can be set in the config file, making restarts unnecessary`. **After:** You can set the flag in the config file. Then a restart is not necessary.

**Before:** `The temperature must be adjusted`. **After:** Adjust the temperature.

### Section 4 — Sentences (Rules 4.1-4.5)

| Rule | Instruction                                                                                           |
| ---- | ----------------------------------------------------------------------------------------------------- |
| 4.1  | Write short and clear sentences.                                                                      |
| 4.2  | Do not omit words or use contractions to shorten sentences. Keep articles, keep "that".               |
| 4.3  | Use a vertical list for complex text.                                                                 |
| 4.4  | Use connecting words between sentences on related topics ("Then", "As a result").                     |
| 4.5  | Put an article (the, a, an) or a demonstrative adjective (this, these) before nouns where applicable. |

Rule 4.2 is the anti-terseness rule. STE is short sentences with complete grammar, not telegraph style:

**Wrong shortening:** `Ensure file exists before running`. **STE:** Make sure that the file exists before you run the command.

### Section 5 — Procedural writing (Rules 5.1-5.5)

| Rule | Instruction                                                                                          |
| ---- | ---------------------------------------------------------------------------------------------------- |
| 5.1  | Maximum 20 words per sentence. Warnings and cautions included.                                       |
| 5.2  | One instruction per sentence, unless two actions happen at the same time.                            |
| 5.3  | Write instructions in the imperative: "Run the migration."                                           |
| 5.4  | Put a required condition before the command, divided by a comma: "If the build fails, read the log." |
| 5.5  | Notes give information, never instructions. Notes get the 25-word limit.                             |

**Before:** `You'll want to grab the API key from the dashboard before configuring the client, which you can do under Settings`. **After:** Get the API key from the dashboard, under Settings. Then configure the client with this key.

### Section 6 — Descriptive writing (Rules 6.1-6.6)

| Rule | Instruction                                                     |
| ---- | --------------------------------------------------------------- |
| 6.1  | Give information gradually: one new fact per sentence.          |
| 6.2  | Use key words and phrases to give the text a logical structure. |
| 6.3  | Maximum 25 words per sentence.                                  |
| 6.4  | Group related information in paragraphs.                        |
| 6.5  | One topic per paragraph.                                        |
| 6.6  | Maximum six sentences per paragraph.                            |

No imperative in descriptive text. Descriptions explain, and procedures instruct.

In this plugin, descriptive text is the explanation register, and it follows `${CLAUDE_PLUGIN_ROOT}/guides/explanations.md`. That guide overrides these rules:

- Rule 6.1: if one fact explains or limits another, join the two with the word that names the relation. Give each unrelated fact its own sentence.
- Rule 6.3: a sentence over 25 words gets a second read. If it carries one line of reasoning, it stays whole. If it is hard to follow on one read, split it.

### Section 7 — Safety instructions (Rules 7.1-7.3)

| Rule | Instruction                                                                    |
| ---- | ------------------------------------------------------------------------------ |
| 7.1  | Use a word that shows the risk level ("WARNING" = injury, "CAUTION" = damage). |
| 7.2  | Start with a clear command or condition.                                       |
| 7.3  | Then give the risk or the possible result.                                     |

Never bury the instruction after the explanation. The pattern transfers directly to destructive CLI flags, irreversible migrations, and dangerous API options.

**Before:** `Note that data loss may occur in some circumstances if the destructive flag happens to be enabled when running against production`. **After:** CAUTION: Do not use the `--force` flag against production. The flag deletes rows that do not match the source.

### Section 8 — Punctuation and word count (Rules 8.1-8.7)

| Rule | Instruction                                                                                                                              |
| ---- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| 8.1  | All standard punctuation is legal except the semicolon. Write two sentences instead.                                                     |
| 8.2  | Use hyphens to connect words that act as one unit.                                                                                       |
| 8.3  | Parentheses are legal for references, item numbers, abbreviations, plural forms, explanations, alternatives.                             |
| 8.4  | In a vertical list, the lead-in colon ends a sentence for word count.                                                                    |
| 8.5  | Text inside parentheses counts as one word.                                                                                              |
| 8.6  | Count as one word each: numbers, numbers with units, abbreviations, alphanumeric identifiers, quoted text, titles, labels, proper nouns. |
| 8.7  | A hyphenated word counts as one word.                                                                                                    |

Rule 8.6 matters for software text: `sqlpipe run --config sqlpipe.yaml` in backticks is quoted text and counts as one word. Long identifiers do not blow your sentence budget.

### Section 9 — Writing practices (Rules 9.1-9.4, GR-1 to GR-8)

| Rule | Instruction                                                                               |
| ---- | ----------------------------------------------------------------------------------------- |
| 9.1  | When a word-for-word replacement does not work, restructure the sentence.                 |
| 9.2  | Use each approved word correctly: approved meaning, approved part of speech.              |
| 9.3  | Do not build phrasal verbs ("go down" → "decrease", "set up" → "install" or "configure"). |
| 9.4  | Keep one consistent style and terminology through the whole document.                     |

General recommendations GR-1 to GR-8: keep the conjunction "that", be careful with "with", give pronouns clear referents, prefer "this + noun" over bare "this", avoid false friends, avoid Latin abbreviations, use inclusive language, and use the possessive apostrophe form only when you are sure it is correct (GR-8: if unsure, do not use it — non-native readers find it hard).

GR-6 for software docs: replace each Latin abbreviation with English words. The slop table below gives each replacement.

## VOCABULARY DISCIPLINE

The official dictionary (~900 approved words, ~1,200 banned words with alternatives) is copyrighted by ASD and is not reproduced here. Its mechanics apply without it: **one word, one meaning, one part of speech.**

Known part-of-speech rulings, useful as patterns:

| Word              | Ruling                                                                                  |
| ----------------- | --------------------------------------------------------------------------------------- |
| test, check, work | Noun only. "Do a test", not "test the pump". "Check that X" becomes "make sure that X". |
| oil               | Noun only as used in STE examples. For the verb, the dictionary gives "lubricate".      |
| help              | Verb only. For the noun, the dictionary gives "aid": "with the aid of".                 |
| fall              | "To move down by gravity" only, never "decrease".                                       |
| follow            | "To come after" only, never "obey". Write "obey the instructions".                      |
| above, below      | Physical positions only. For limits write "more than", "less than".                     |

### The modal ladder

| You wrote                          | STE writes                                                                                                                   |
| ---------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| should (requirement)               | must                                                                                                                         |
| should (recommendation)            | The action and its condition: "If X, do Y."                                                                                  |
| may / might / could (possibility)  | can                                                                                                                          |
| may have / might have / could have | Say what is not known. See "Keep the uncertainty" below.                                                                     |
| may (permission)                   | can                                                                                                                          |
| would (hypothetical)               | Restructure: "If X occurs, Y occurs." In an explanation, keep it for a case that is not real (`guides/explanations.md`, R2). |

This ladder is for a procedure. An explanation keeps `would` and `could` for a case that is not real, and `might` for an uncertain outcome. Rule R2 of `${CLAUDE_PLUGIN_ROOT}/guides/explanations.md` gives examples.

### Keep the uncertainty

A hedge about a fact is content, so a rewrite that deletes the hedge makes a different claim. `can` fits a general possibility, as in "a restart can drop the task". It does not fit one event that is not certain.

- If the source is not certain, say what is not known.
- Never turn a possibility into a fact.
- Never add a cause, a number, or a frequency that the source does not give.

**Before:** `The request may have failed`. **Wrong:** The request failed. **After:** It is not known if the request failed. **In an explanation:** The request might have failed.

A hedge that carries no uncertainty, as in `this may potentially help to improve`, is filler. Delete it.

### Slop-to-simple substitutions

This table is ours, not the ASD dictionary. It maps the words AI-generated docs overuse to plain replacements. If the word carries no fact, delete it instead of replacing it.

| Slop                                           | Write instead                                         |
| ---------------------------------------------- | ----------------------------------------------------- |
| leverage, utilize                              | use                                                   |
| in order to                                    | to                                                    |
| prior to                                       | before                                                |
| ensure                                         | make sure that                                        |
| it is worth noting that                        | (delete)                                              |
| it's important to, crucially                   | (delete — state the fact)                             |
| simply, just, easily, seamlessly, effortlessly | (delete)                                              |
| robust, powerful, comprehensive, performant    | (delete, or give the measurable property)             |
| functionality                                  | function, feature                                     |
| enables you to, allows you to                  | you can                                               |
| is designed to, aims to                        | (delete — say what it does)                           |
| facilitate                                     | help, make possible                                   |
| dive into, delve into                          | read, examine                                         |
| when it comes to                               | for                                                   |
| in the event that                              | if                                                    |
| due to the fact that                           | because                                               |
| as needed, as necessary                        | (state the condition)                                 |
| and/or                                         | Pick one, or write "X, or Y, or both"                 |
| e.g. / i.e. / etc.                             | for example / that is / (name the items)              |
| gracefully handles                             | (say what it does: "retries three times, then stops") |
| out of the box                                 | by default                                            |
| under the hood                                 | internally                                            |
| blazingly fast, state-of-the-art               | fast (give the number) / (delete)                     |
| streamline                                     | make simpler, make faster                             |
| plethora, myriad                               | many                                                  |
| addresses the issue, tackles                   | corrects the fault, removes the error                 |

### Consistency pass

Collapse these common rotations to one term each (Rules 1.11, 9.4):

- check / verify / confirm / validate / ensure → pick one
- config / configuration / settings / options → pick one
- delete / remove / drop / destroy → one per meaning, kept consistent
- error / issue / problem / failure → "error" for errors, "failure" for failed operations
- run / execute / invoke / launch → pick one
- show / display / render / present → pick one

## Untouchables

These are technical names (Rules 1.5, 8.6). Leave them exact, even when they break vocabulary rules:

- Code blocks, inline code, identifiers, CLI commands, flags, file paths
- Quoted error messages and log lines
- Product names, API endpoint names, config keys
- Numbers with units — each counts as one word in the sentence limit

## Beyond Documentation

Same rules, different targets. Full adaptations in `references/use-cases.md`:

- **Error messages**: state what happened (simple past), the cause if known, then the fix as an imperative. No "Oops", no "Please ensure", no apology filler.
- **Runbooks**: STE's home turf. Imperative steps, conditions first, warnings before the step.
- **Incident reports**: simple past only. `We have identified an issue that may have impacted` becomes "Between 14:02 and 14:31 UTC, 12% of requests failed."
- **Release notes**: breaking changes follow the warning pattern — command first, risk second.
- **Agent instructions (prompts, AGENTS.md)**: a system prompt is a procedure for a reader that cannot ask questions. One instruction per sentence, no `should`, condition first.
- **Translation prep**: STE's original job. One meaning per word plus complete grammar removes most translation ambiguity.

## Self-Check Before You Deliver

This step is not optional. Run these checks on your draft:

1. Count words in your three longest sentences. Split an instruction over 20 words. If an explanation runs over 25 words, read it again. If it holds separate facts, split it.
2. Search your draft for: `'ll`, `'re`, `'s` (contraction), `has been`, `have been`, `should`, `-ing` verbs after a comma, semicolons. A message between people (a review body, a PR comment, a chat message) can keep its contractions and progressive verbs. An explanation in it can also keep present perfect verbs and `should`.
3. Search for every `if` and `when`. Each one stands at the START of its sentence, before the command. "Increase the timeout if the network is slow" → "If the network is slow, increase the timeout."
4. Search for the verbs you did NOT pick in Your Task step 3 (the check/verify/confirm set). Replace every hit with your chosen verb.
5. In a rewrite, find each hedge in the source. Make sure that the draft keeps each real uncertainty and adds no new fact.

Fix what you find, then deliver. For a full audit, run `references/checklist.md`.

## Full Example

**Before (real unedited AI output):**

```text
Connection timeouts. If sqlpipe hangs or fails with
`dial tcp: i/o timeout`, check that the host running sqlpipe can reach the
Postgres port (usually 5432) — this is often a security group or firewall rule
blocking the connection. If you're connecting to a managed database (RDS,
Cloud SQL, etc.), confirm the instance allows connections from sqlpipe's IP.
You can also try increasing `source.connect_timeout_seconds` in your config,
since a slow network path can trip the default timeout even when the
connection eventually succeeds.
```

**After (classified procedural, verb = "make sure", conditions first, one instruction per sentence):**

> **Connection timeouts.** sqlpipe stops with `dial tcp: i/o timeout` when it cannot reach the Postgres port (5432 by default).
>
> 1. Make sure that the host that runs sqlpipe can reach the Postgres port. A firewall or security group usually blocks it.
> 2. If the database is managed (RDS, Cloud SQL), make sure that the instance accepts connections from the IP of sqlpipe.
> 3. If the network is slow, increase `source.connect_timeout_seconds` in the configuration.

What changed:

- Each 40-word sentence became sentences under 20 words.
- The contraction `you're` is gone.
- `check` and `confirm` became "make sure that".
- Each condition moved before its command.
- The Latin abbreviation is gone.
- Code and error strings stayed exact.

## Limits

STE is for technical facts and instructions. Do not apply it to marketing copy, blog voice, or brand writing, because it deletes persuasion by design. When a user asks for STE on marketing text, say so and offer it for the docs instead.

This skill is an unofficial aid. It is not affiliated with or endorsed by ASD or STEMG, and no tool can guarantee STE compliance. ASD-STE100 is a registered trademark of ASD. The official standard is a free download at asd-ste100.org.

## References

- `references/checklist.md` — full verification pass with searchable patterns, for check mode and final audits
- `references/use-cases.md` — long-form adaptations: error messages, runbooks, incident reports, commits, UI copy, i18n
