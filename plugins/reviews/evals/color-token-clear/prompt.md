---
description: "The change adds Alert.css with the design tokens. Legacy.css holds old raw values outside the diff."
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
--- /dev/null
+++ b/src/components/Alert.css
@@ -0,0 +1,5 @@
+.alert {
+  padding: var(--space-2) var(--space-4);
+  border-radius: var(--radius-sm);
+  color: var(--color-danger);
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