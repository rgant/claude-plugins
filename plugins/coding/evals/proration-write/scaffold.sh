#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src tests
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "billing",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/*.test.ts"
  }
}
__CASE_FILE_END__
cat > 'src/billing.ts' <<'__CASE_FILE_END__'
/** Format an amount, such as 1250, as "$12.50". */
export function formatCents(cents: number): string {
  return `$${(cents / 100).toFixed(2)}`;
}

/** Return the refund for the days that are left. *day* is the day of the cancellation, and 1 is the first day of the period. */
export function refundCents(priceCents: number, day: number, daysInPeriod: number): number {
  const daysLeft = daysInPeriod - day + 1;
  return Math.round((priceCents * daysLeft) / daysInPeriod);
}
__CASE_FILE_END__
cat > 'tests/billing.test.ts' <<'__CASE_FILE_END__'
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { formatCents } from '../src/billing.ts';

test('an amount has two decimal places', () => {
  assert.equal(formatCents(1250), '$12.50');
});
__CASE_FILE_END__
