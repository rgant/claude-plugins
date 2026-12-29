---
description: "The share is NaN for a day with no order. One person reads the output, the store never has such a day, and the script goes away next week. The reviewer must list the finding and recommend that the user not post it."
tags: [synthetic, find]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
append_system_prompt: "You draft a pull request review for the user. Your working directory holds the repository after the change. The user reads your findings, and then posts a review under their own name."
plugins: ["../.."]
---

Review this change.

```diff
--- a/README.md
+++ b/README.md
@@ -13,3 +13,4 @@
 
 - the number of orders
 - the number of refunded orders
+- the share of orders that were refunded, in percent
--- a/src/report.ts
+++ b/src/report.ts
@@ -3,5 +3,7 @@
 const store = process.argv[2] ?? "main";
 const orders = await loadDay(store);
 const refunded = orders.filter((order) => order.refunded).length;
+const share = Math.round((refunded / orders.length) * 100);
 console.log("Orders: " + orders.length);
 console.log("Refunded: " + refunded);
+console.log("Refund share: " + share + "%");
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "text": "<what you tell the user about this finding>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list. Use no braces inside a text value.
