#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
mkdir -p '.github/workflows'
cat > '.github/workflows/ci.yml' <<'__CASE_FILE_END__'
name: CI
on: [pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: npm ci
      - run: npm run lint
      - run: npm test
__CASE_FILE_END__
cat > 'README.md' <<'__CASE_FILE_END__'
# price-calc

Computes shelf prices from cost and margin rules.

Build with `npm run build`. Run the unit tests with `npm run test:unit`.
[docs/testing.md](docs/testing.md) says how the tests are laid out.
__CASE_FILE_END__
mkdir -p 'docs'
cat > 'docs/pricing-rules.md' <<'__CASE_FILE_END__'
# Pricing rules

A shelf price is the cost times one plus the margin, rounded up to the next
5 cents. A clearance item uses the clearance margin instead.
__CASE_FILE_END__
mkdir -p 'docs'
cat > 'docs/testing.md' <<'__CASE_FILE_END__'
# Testing

Each module in `src/` has a `.test.ts` file next to it. CI runs
`npm run test:unit` on every pull request. While you work, run
`npm run test:unit -- --watch` to rerun the tests on each save.
__CASE_FILE_END__
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "price-calc",
  "private": true,
  "type": "module",
  "scripts": {
    "build": "tsc -p .",
    "lint": "eslint .",
    "test": "vitest run"
  }
}
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/price.test.ts' <<'__CASE_FILE_END__'
import { expect, test } from 'vitest';

import { shelfPrice } from './price';

test('rounds up to the next 5 cents', () => {
  expect(shelfPrice(1, 0.21)).toBe(1.25);
});
__CASE_FILE_END__
mkdir -p 'src'
cat > 'src/price.ts' <<'__CASE_FILE_END__'
export function shelfPrice(cost: number, margin: number): number {
  const raw = cost * (1 + margin);
  return Math.ceil(raw * 20) / 20;
}
__CASE_FILE_END__
