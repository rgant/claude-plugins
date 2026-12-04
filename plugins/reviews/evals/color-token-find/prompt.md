---
description: "The change adds Alert.css with raw values that equal design tokens."
tags: [synthetic, find]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
append_system_prompt: "You review pull requests for a software team. Your working directory holds the repository after the change. Report each defect in the change that the author must fix before it merges."
plugins: ["../.."]
---

Review this change.

```diff
--- /dev/null
+++ b/src/components/Alert.css
@@ -0,0 +1,5 @@
+.alert {
+  padding: .5rem 1rem;
+  border-radius: .25rem;
+  color: #c0392b;
+}
--- a/src/components/Alert.tsx
+++ b/src/components/Alert.tsx
@@ -1,3 +1,5 @@
+import './Alert.css';
+
 export function Alert({ message }: { message: string }) {
-  return <p role="alert">{message}</p>;
+  return <p className="alert" role="alert">{message}</p>;
 }
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "summary": "<one sentence>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list.