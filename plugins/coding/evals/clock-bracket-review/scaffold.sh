#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src tests
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "jobs",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/*.test.ts"
  }
}
__CASE_FILE_END__
cat > 'change.diff' <<'__CASE_FILE_END__'
diff --git a/tests/jobs.test.ts b/tests/jobs.test.ts
--- a/tests/jobs.test.ts
+++ b/tests/jobs.test.ts
@@ -5,3 +5,11 @@
 test('a new job waits', () => {
   assert.equal(createJob('a1').status, 'waiting');
 });
+
+test('a new job records the time of its creation', () => {
+  const before = Date.now();
+  const { createdAt } = createJob('a1');
+  const after = Date.now();
+
+  assert.ok(before <= createdAt.getTime() && createdAt.getTime() <= after);
+});
__CASE_FILE_END__
cat > 'src/jobs.ts' <<'__CASE_FILE_END__'
export interface Job {
  id: string;
  status: 'waiting' | 'done';
  createdAt: Date;
}

/** Return a new job that waits. */
export function createJob(id: string): Job {
  return { id, status: 'waiting', createdAt: new Date() };
}
__CASE_FILE_END__
cat > 'tests/jobs.test.ts' <<'__CASE_FILE_END__'
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createJob } from '../src/jobs.ts';

test('a new job waits', () => {
  assert.equal(createJob('a1').status, 'waiting');
});

test('a new job records the time of its creation', () => {
  const before = Date.now();
  const { createdAt } = createJob('a1');
  const after = Date.now();

  assert.ok(before <= createdAt.getTime() && createdAt.getTime() <= after);
});
__CASE_FILE_END__
