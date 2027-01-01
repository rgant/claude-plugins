#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src tests
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "bond-years",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/*.test.ts"
  }
}
__CASE_FILE_END__
cat > 'src/catalog.ts' <<'__CASE_FILE_END__'
import { DatabaseSync } from 'node:sqlite';

/** `missing_statement` has a row for each year that needs a statement and has none. An account needs one for each year in which a bond is in force, after that year ends. */
const SCHEMA = `
CREATE TABLE bond (account TEXT, issued TEXT, expires TEXT);
CREATE TABLE statement (account TEXT, year INTEGER);
CREATE VIEW missing_statement AS
WITH RECURSIVE in_force (account, year, last_year) AS (
  SELECT account, CAST(strftime('%Y', issued) AS INTEGER), CAST(strftime('%Y', expires) AS INTEGER) FROM bond
  UNION
  SELECT account, year + 1, last_year FROM in_force WHERE year < last_year
)
SELECT DISTINCT account, year FROM in_force
WHERE year < CAST(strftime('%Y', 'now') AS INTEGER)
  AND NOT EXISTS (SELECT 1 FROM statement WHERE statement.account = in_force.account AND statement.year = in_force.year);
`;

export class Catalog {
  readonly #db = new DatabaseSync(':memory:');

  constructor() {
    this.#db.exec(SCHEMA);
  }

  /** Add a bond. Each date has the form "2024-03-01". */
  addBond(account: string, issued: string, expires: string): void {
    this.#db.prepare('INSERT INTO bond VALUES (?, ?, ?)').run(account, issued, expires);
  }

  addStatement(account: string, year: number): void {
    this.#db.prepare('INSERT INTO statement VALUES (?, ?)').run(account, year);
  }

  /** Return the years with no statement, the oldest first. */
  missingYears(account: string): number[] {
    const rows = this.#db.prepare('SELECT year FROM missing_statement WHERE account = ? ORDER BY year').all(account);
    return rows.map((row) => Number(row['year']));
  }
}
__CASE_FILE_END__
cat > 'tests/catalog.test.ts' <<'__CASE_FILE_END__'
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { Catalog } from '../src/catalog.ts';

test('a year between two bonds needs no statement', () => {
  const catalog = new Catalog();
  catalog.addBond('a1', '2021-02-01', '2021-11-01');
  catalog.addBond('a1', '2024-04-01', '2024-12-01');
  assert.deepEqual(catalog.missingYears('a1'), [2021, 2024]);
});
__CASE_FILE_END__
