#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src tests
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "job-worker",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/*.test.ts"
  }
}
__CASE_FILE_END__
cat > 'src/worker.ts' <<'__CASE_FILE_END__'
export interface Job {
  id: string;
  run: () => Promise<void>;
}

export interface Summary {
  done: number;
  failed: number;
}

/** Run each job in order. A job that fails does not stop the jobs after it. */
export async function runJobs(jobs: Job[], log: (line: string) => void = console.error): Promise<Summary> {
  const summary: Summary = { done: 0, failed: 0 };
  for (const job of jobs) {
    try {
      await job.run();
      summary.done += 1;
    } catch (error) {
      summary.failed += 1;
      log(`Job failed: ${error instanceof Error ? error.message : String(error)}`);
    }
  }
  return summary;
}
__CASE_FILE_END__
cat > 'tests/worker.test.ts' <<'__CASE_FILE_END__'
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { runJobs } from '../src/worker.ts';

test('a job that fails does not stop the next job', async () => {
  const jobs = [
    { id: 'a1', run: () => Promise.reject(new Error('no disk space')) },
    { id: 'b2', run: () => Promise.resolve() },
  ];
  assert.deepEqual(await runJobs(jobs, () => {}), { done: 1, failed: 1 });
});
__CASE_FILE_END__
