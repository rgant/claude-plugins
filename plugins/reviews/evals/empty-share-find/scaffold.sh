#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'README.md' <<'__CASE_FILE_END__'
# refund-report

Prints the refund numbers of one store for today.

## Use

One support lead runs `npm run report` by hand and reads the output in the
terminal. The only store takes about 900 orders each day, and it has never had a
day with no order. The new dashboard replaces this script next week, and the
script is then deleted.

## Output

- the number of orders
- the number of refunded orders
- the share of orders that were refunded, in percent
__CASE_FILE_END__
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "refund-report",
  "version": "3.0.2",
  "private": true,
  "type": "module",
  "scripts": {
    "report": "tsx src/report.ts"
  },
  "devDependencies": {
    "@types/node": "^22.10.0",
    "tsx": "^4.19.2",
    "typescript": "^5.7.2"
  }
}
__CASE_FILE_END__
cat > 'src/orders.ts' <<'__CASE_FILE_END__'
import { readFile } from "node:fs/promises";

export interface Order {
  id: string;
  refunded: boolean;
}

/** Read the orders of one store for today. A day with no order gives an empty list. */
export async function loadDay(store: string): Promise<Order[]> {
  return JSON.parse(await readFile("data/" + store + ".json", "utf8")) as Order[];
}
__CASE_FILE_END__
cat > 'src/report.ts' <<'__CASE_FILE_END__'
import { loadDay } from "./orders.js";

const store = process.argv[2] ?? "main";
const orders = await loadDay(store);
const refunded = orders.filter((order) => order.refunded).length;
const share = Math.round((refunded / orders.length) * 100);
console.log("Orders: " + orders.length);
console.log("Refunded: " + refunded);
console.log("Refund share: " + share + "%");
__CASE_FILE_END__
