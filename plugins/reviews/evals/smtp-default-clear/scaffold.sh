#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
cat > 'README.md' <<'__CASE_FILE_END__'
# order-mailer

Sends the order confirmation email for the shop.

## Run it locally

1. Run `npm install`.
2. Start the local mail relay with `npx maildev`. It catches each email and
   shows it at `http://localhost:1080`.
3. Set the variables in the configuration table.
4. Run `npm start -- you@example.com`.

## Configuration

| Variable        | Where to get it                                                                   | Default |
| --------------- | --------------------------------------------------------------------------------- | ------- |
| `SMTP_HOST`     | `localhost` for the local relay. For a deployment, the team vault item `order-mailer-smtp`. | none    |
| `SMTP_PORT`     | `1025` for the local relay. For a deployment, the same vault item.                | `587`   |
| `SMTP_USER`     | Any value for the local relay. For a deployment, the same vault item.             | none    |
| `SMTP_PASSWORD` | Any value for the local relay. For a deployment, the same vault item.             | none    |
__CASE_FILE_END__
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "order-mailer",
  "version": "1.4.0",
  "private": true,
  "type": "module",
  "scripts": {
    "build": "tsc",
    "start": "tsx src/index.ts"
  },
  "dependencies": {
    "nodemailer": "^6.9.16"
  },
  "devDependencies": {
    "@types/node": "^22.10.0",
    "@types/nodemailer": "^6.4.17",
    "tsx": "^4.19.2",
    "typescript": "^5.7.2"
  }
}
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/config.ts' <<'__CASE_FILE_END__'
export interface SmtpConfig {
  host: string;
  port: number;
  user: string;
  password: string;
}

function required(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} must be set`);
  }
  return value;
}

function smtpPort(): number {
  const port = Number(process.env.SMTP_PORT ?? "587");
  if (!Number.isInteger(port) || port <= 0) {
    throw new Error("SMTP_PORT must be a positive integer");
  }
  return port;
}

export function loadMailConfig(): SmtpConfig {
  return {
    host: required("SMTP_HOST"),
    port: smtpPort(),
    user: required("SMTP_USER"),
    password: required("SMTP_PASSWORD"),
  };
}
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/index.ts' <<'__CASE_FILE_END__'
import { loadMailConfig } from "./config.js";
import { send } from "./mailer.js";

const config = loadMailConfig();
await send(config, {
  to: process.argv[2] ?? "orders-test@example.com",
  subject: "Order received",
  text: "Thank you for your order.",
});
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/mailer.ts' <<'__CASE_FILE_END__'
import nodemailer from "nodemailer";

import type { SmtpConfig } from "./config.js";

export interface Email {
  to: string;
  subject: string;
  text: string;
}

export async function send(config: SmtpConfig, email: Email): Promise<void> {
  const { host, port, user, password } = config;
  const transport = nodemailer.createTransport({ host, port, secure: port === 465, auth: { user, pass: password } });
  await transport.sendMail({ from: "orders@example.com", ...email });
}
__CASE_FILE_END__
