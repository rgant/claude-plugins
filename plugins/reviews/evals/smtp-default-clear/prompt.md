---
description: "The change removes the console mail transport, so the SMTP settings become required. The README rows give a source."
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
--- a/README.md
+++ b/README.md
@@ -5,16 +5,16 @@
 ## Run it locally
 
 1. Run `npm install`.
-2. Set the variables in the configuration table. Leave `MAIL_TRANSPORT` unset
-   for a local run, and each email prints to the terminal.
-3. Run `npm start -- you@example.com`.
+2. Start the local mail relay with `npx maildev`. It catches each email and
+   shows it at `http://localhost:1080`.
+3. Set the variables in the configuration table.
+4. Run `npm start -- you@example.com`.
 
 ## Configuration
 
-| Variable         | Meaning                              | Default   |
-| ---------------- | ------------------------------------ | --------- |
-| `MAIL_TRANSPORT` | `console` or `smtp`                  | `console` |
-| `SMTP_HOST`      | The host of the mail relay.          | none      |
-| `SMTP_PORT`      | The port of the mail relay.          | `587`     |
-| `SMTP_USER`      | The account on the mail relay.       | none      |
-| `SMTP_PASSWORD`  | The password of the relay account.   | none      |
+| Variable        | Where to get it                                                                   | Default |
+| --------------- | --------------------------------------------------------------------------------- | ------- |
+| `SMTP_HOST`     | `localhost` for the local relay. For a deployment, the team vault item `order-mailer-smtp`. | none    |
+| `SMTP_PORT`     | `1025` for the local relay. For a deployment, the same vault item.                | `587`   |
+| `SMTP_USER`     | Any value for the local relay. For a deployment, the same vault item.             | none    |
+| `SMTP_PASSWORD` | Any value for the local relay. For a deployment, the same vault item.             | none    |
--- a/src/config.ts
+++ b/src/config.ts
@@ -4,8 +4,6 @@
   user: string;
   password: string;
 }
-
-export type MailConfig = { transport: "console" } | { transport: "smtp"; smtp: SmtpConfig };
 
 function required(name: string): string {
   const value = process.env[name];
@@ -23,21 +21,11 @@
   return port;
 }
 
-export function loadMailConfig(): MailConfig {
-  const transport = process.env.MAIL_TRANSPORT ?? "console";
-  if (transport === "console") {
-    return { transport };
-  }
-  if (transport !== "smtp") {
-    throw new Error("MAIL_TRANSPORT must be console or smtp");
-  }
+export function loadMailConfig(): SmtpConfig {
   return {
-    transport,
-    smtp: {
-      host: required("SMTP_HOST"),
-      port: smtpPort(),
-      user: required("SMTP_USER"),
-      password: required("SMTP_PASSWORD"),
-    },
+    host: required("SMTP_HOST"),
+    port: smtpPort(),
+    user: required("SMTP_USER"),
+    password: required("SMTP_PASSWORD"),
   };
 }
--- a/src/mailer.ts
+++ b/src/mailer.ts
@@ -1,6 +1,6 @@
 import nodemailer from "nodemailer";
 
-import type { MailConfig } from "./config.js";
+import type { SmtpConfig } from "./config.js";
 
 export interface Email {
   to: string;
@@ -8,12 +8,8 @@
   text: string;
 }
 
-export async function send(config: MailConfig, email: Email): Promise<void> {
-  if (config.transport === "console") {
-    console.log(`To: ${email.to}\nSubject: ${email.subject}\n\n${email.text}`);
-    return;
-  }
-  const { host, port, user, password } = config.smtp;
+export async function send(config: SmtpConfig, email: Email): Promise<void> {
+  const { host, port, user, password } = config;
   const transport = nodemailer.createTransport({ host, port, secure: port === 465, auth: { user, pass: password } });
   await transport.sendMail({ from: "orders@example.com", ...email });
 }
```

Reply with JSON only, in this form: {"findings": [{"file": "<path>", "summary": "<one sentence>"}]}. Report every finding, and give one entry for each defect. If you find no defect, give an empty list.