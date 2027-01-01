#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src tests
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "lists",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/*.test.ts"
  }
}
__CASE_FILE_END__
cat > 'src/lists.ts' <<'__CASE_FILE_END__'
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Return the month that the name of a list gives, such as "2024-03". A future month is a typo, so it is an error. */
export function listMonth(fileName: string): string {
  const [, name = '', year = ''] = / - ([A-Z][a-z]{2}) (\d{4})\.xlsx$/.exec(fileName) ?? [];
  const index = MONTHS.indexOf(name);
  if (index === -1) {
    throw new Error(`The list '${fileName}' names no month`);
  }
  const month = `${year}-${String(index + 1).padStart(2, '0')}`;
  if (month > new Date().toISOString().slice(0, 7)) {
    throw new Error(`The list '${fileName}' names a future month, ${month}`);
  }
  return month;
}
__CASE_FILE_END__
cat > 'tests/lists.test.ts' <<'__CASE_FILE_END__'
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { listMonth } from '../src/lists.ts';

test('the month comes from the name of the list', () => {
  assert.equal(listMonth('All Active Bonds - Mar 2024.xlsx'), '2024-03');
});

test('a name with no month is refused', () => {
  assert.throws(() => listMonth('All Active Bonds.xlsx'), /month/);
});

test('a month after the current month is refused', () => {
  const year = new Date().getUTCFullYear() + 1;
  assert.throws(() => listMonth(`All Active Bonds - Dec ${year}.xlsx`), /future/);
});
__CASE_FILE_END__
