#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src tests
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "rates",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/*.test.ts"
  }
}
__CASE_FILE_END__
cat > 'change.diff' <<'__CASE_FILE_END__'
diff --git a/src/rates.ts b/src/rates.ts
--- a/src/rates.ts
+++ b/src/rates.ts
@@ -2,6 +2,6 @@
 export async function fetchRates(baseUrl: string): Promise<Record<string, number>> {
   const response = await fetch(`${baseUrl}/rates`, {
-    headers: { accept: 'application/json' },
+    headers: { accept: 'application/json', 'user-agent': 'acme-rates (ops@example.com)' },
     signal: AbortSignal.timeout(10_000),
   });
   if (!response.ok) {
__CASE_FILE_END__
cat > 'src/rates.ts' <<'__CASE_FILE_END__'
/** Get the exchange rates of today from the vendor. */
export async function fetchRates(baseUrl: string): Promise<Record<string, number>> {
  const response = await fetch(`${baseUrl}/rates`, {
    headers: { accept: 'application/json', 'user-agent': 'acme-rates (ops@example.com)' },
    signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok) {
    throw new Error(`The rates request failed with status ${response.status}.`);
  }
  return (await response.json()) as Record<string, number>;
}
__CASE_FILE_END__
cat > 'tests/rates.test.ts' <<'__CASE_FILE_END__'
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import type { AddressInfo } from 'node:net';
import { test } from 'node:test';
import { fetchRates } from '../src/rates.ts';

async function withServer(status: number, body: string, use: (baseUrl: string) => Promise<void>): Promise<void> {
  const server = createServer((_request, response) => response.writeHead(status).end(body));
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  try {
    await use(`http://127.0.0.1:${(server.address() as AddressInfo).port}`);
  } finally {
    server.close();
  }
}

test('the rates come from the vendor', async () => {
  await withServer(200, '{"EUR":0.9}', async (baseUrl) => {
    assert.deepEqual(await fetchRates(baseUrl), { EUR: 0.9 });
  });
});

test('a failed request names the status', async () => {
  await withServer(503, '', async (baseUrl) => {
    await assert.rejects(fetchRates(baseUrl), { message: 'The rates request failed with status 503.' });
  });
});
__CASE_FILE_END__
