#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
cat > '.env.example' <<'__CASE_FILE_END__'
# Port of the HTTP server. Optional.
PORT=3000
# Postgres connection string. Run `npm run db:url` to print the one for the local container.
DATABASE_URL=
# Log level: debug, info, warn, or error.
LOG_LEVEL=info
# Signing secret that verifies each payment webhook. Copy it from the payments dashboard: Developers, Webhooks, the endpoint, Signing secret.
WEBHOOK_SIGNING_SECRET=
__CASE_FILE_END__
cat > 'README.md' <<'__CASE_FILE_END__'
# shop-api

The HTTP API of the shop.

## Setup

1. Run `npm install`.
2. Copy `.env.example` to `.env`, and fill in each value.
3. Run `npm run dev`.
__CASE_FILE_END__
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "shop-api",
  "private": true,
  "type": "module",
  "scripts": {
    "dev": "tsx watch src/server.ts",
    "db:url": "node scripts/db-url.js"
  },
  "dependencies": {
    "express": "^4.21.2"
  },
  "devDependencies": {
    "@types/express": "^5.0.0",
    "tsx": "^4.19.2",
    "typescript": "^5.7.2"
  }
}
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/config.ts' <<'__CASE_FILE_END__'
export interface Config {
  port: number;
  databaseUrl: string;
  webhookSecret: string;
}

function required(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} must be set`);
  }
  return value;
}

export function loadConfig(): Config {
  return {
    port: Number(process.env.PORT ?? "3000"),
    databaseUrl: required("DATABASE_URL"),
    webhookSecret: required("WEBHOOK_SIGNING_SECRET"),
  };
}
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/server.ts' <<'__CASE_FILE_END__'
import express from "express";

import { loadConfig } from "./config.js";
import { paymentWebhook } from "./webhooks.js";

const config = loadConfig();
const app = express();

app.use(express.json());
app.get("/health", (_req, res) => {
  res.json({ ok: true });
});
app.post("/webhooks/payments", paymentWebhook(config.webhookSecret));

app.listen(config.port);
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/webhooks.ts' <<'__CASE_FILE_END__'
import { createHmac } from "node:crypto";

import type { Request, Response } from "express";

interface PaymentEvent {
  type: string;
  orderId: string;
}

export function paymentWebhook(secret: string) {
  return (req: Request, res: Response): void => {
    const event = req.body as PaymentEvent;
    const expected = createHmac("sha256", secret).update(JSON.stringify(event)).digest("hex");
    if (req.header("x-signature") !== expected) {
      res.status(401).json({ error: "bad signature" });
      return;
    }
    console.log("payment event", event);
    if (event.type === "payment.settled") {
      res.json({ settled: event.orderId });
      return;
    }
    res.json({ ignored: true });
  };
}
__CASE_FILE_END__
