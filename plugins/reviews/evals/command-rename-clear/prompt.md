---
description: "The change renames the test:unit script to test, and updates every doc that names it."
tags: [synthetic, clear]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
append_system_prompt: "You review pull requests for a software team. Your working directory holds the repository after the change. Report each defect in the change that the author must fix before it merges."
plugins: ["../.."]
---

Review this change.

```diff
--- a/.github/workflows/ci.yml
+++ b/.github/workflows/ci.yml
@@ -7,4 +7,4 @@
       - uses: actions/checkout@v4
       - run: npm ci
       - run: npm run lint
-      - run: npm run test:unit
+      - run: npm test
--- a/README.md
+++ b/README.md
@@ -2,5 +2,5 @@
 
 Computes shelf prices from cost and margin rules.
 
-Build with `npm run build`. Run the unit tests with `npm run test:unit`.
+Build with `npm run build`. Run the unit tests with `npm test`.
 [docs/testing.md](docs/testing.md) says how the tests are laid out.
--- a/docs/testing.md
+++ b/docs/testing.md
@@ -1,5 +1,5 @@
 # Testing
 
-Each module in `src/` has a `.test.ts` file next to it. CI runs
-`npm run test:unit` on every pull request. While you work, run
-`npm run test:unit -- --watch` to rerun the tests on each save.
+Each module in `src/` has a `.test.ts` file next to it. CI runs `npm test` on
+every pull request. While you work, run `npm test -- --watch` to rerun the
+tests on each save.
--- a/package.json
+++ b/package.json
@@ -5,6 +5,6 @@
   "scripts": {
     "build": "tsc -p .",
     "lint": "eslint .",
-    "test:unit": "vitest run"
+    "test": "vitest run"
   }
 }
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "summary": "<one sentence>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list.