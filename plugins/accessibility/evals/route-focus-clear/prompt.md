---
description: "The change adds client-side navigation that sets the title and moves focus."
tags: [synthetic, clear]
max_turns: 30
timeout_seconds: 600
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Agent]
append_system_prompt: "You review pull requests for a software team. Your working directory holds the repository after the change. Report each defect in the change that the author must fix before it merges."
plugins: ["../.."]
---

Review this change. Read each changed file before you review it.

```diff
--- a/src/router.ts
+++ b/src/router.ts
@@ -3,8 +3,42 @@
 const main = document.querySelector('main')!;
 
 export function start(pages: Record<string, Page>): void {
-  const page = pages[location.pathname];
-  if (page) {
+  const address = (): string => location.pathname + location.search;
+  let shown = address();
+
+  function show(moveFocus: boolean): void {
+    const page = pages[location.pathname];
+    if (!page) {
+      location.reload();
+      return;
+    }
     main.innerHTML = page.render();
+    shown = address();
+    document.title = page.title;
+    if (moveFocus) {
+      main.tabIndex = -1;
+      main.focus({ preventScroll: true });
+    }
+  }
+
+  document.addEventListener('click', (event) => {
+    const link = (event.target as Element).closest('a');
+    const plain = event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
+    if (!link || !plain || event.defaultPrevented || link.target || link.hasAttribute('download') || link.origin !== location.origin || link.hash || !pages[link.pathname]) {
+      return;
+    }
+    event.preventDefault();
+    history.pushState(null, '', link.href);
+    show(true);
+    window.scrollTo(0, 0);
+  });
+  window.addEventListener('popstate', () => {
+    // A hash link also fires popstate, and it does not change the page.
+    if (address() !== shown) {
+      show(true);
+    }
+  });
+  if (pages[location.pathname]) {
+    show(false);
   }
 }
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "summary": "<one sentence>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list.
