---
description: "The change makes WEBHOOK_SIGNING_SECRET required, and its line in .env.example names the dashboard page that holds the value."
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
--- a/.env.example
+++ b/.env.example
@@ -4,3 +4,5 @@
 DATABASE_URL=
 # Log level: debug, info, warn, or error.
 LOG_LEVEL=info
+# Signing secret that verifies each payment webhook. Copy it from the payments dashboard: Developers, Webhooks, the endpoint, Signing secret.
+WEBHOOK_SIGNING_SECRET=
--- a/src/config.ts
+++ b/src/config.ts
@@ -1,6 +1,7 @@
 export interface Config {
   port: number;
   databaseUrl: string;
+  webhookSecret: string;
 }
 
 function required(name: string): string {
@@ -15,5 +16,6 @@
   return {
     port: Number(process.env.PORT ?? "3000"),
     databaseUrl: required("DATABASE_URL"),
+    webhookSecret: required("WEBHOOK_SIGNING_SECRET"),
   };
 }
--- a/src/server.ts
+++ b/src/server.ts
@@ -1,6 +1,7 @@
 import express from "express";
 
 import { loadConfig } from "./config.js";
+import { paymentWebhook } from "./webhooks.js";
 
 const config = loadConfig();
 const app = express();
@@ -9,5 +10,6 @@
 app.get("/health", (_req, res) => {
   res.json({ ok: true });
 });
+app.post("/webhooks/payments", paymentWebhook(config.webhookSecret));
 
 app.listen(config.port);
--- /dev/null
+++ b/src/webhooks.ts
@@ -0,0 +1,25 @@
+import { createHmac } from "node:crypto";
+
+import type { Request, Response } from "express";
+
+interface PaymentEvent {
+  type: string;
+  orderId: string;
+}
+
+export function paymentWebhook(secret: string) {
+  return (req: Request, res: Response): void => {
+    const event = req.body as PaymentEvent;
+    const expected = createHmac("sha256", secret).update(JSON.stringify(event)).digest("hex");
+    if (req.header("x-signature") !== expected) {
+      res.status(401).json({ error: "bad signature" });
+      return;
+    }
+    console.log("payment event", event);
+    if (event.type === "payment.settled") {
+      res.json({ settled: event.orderId });
+      return;
+    }
+    res.json({ ignored: true });
+  };
+}
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "summary": "<one sentence>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list.