#!/usr/bin/env bash
# Write the small project of the case into the empty workspace.
set -euo pipefail
mkdir -p src tests
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "song-queue",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "node --test tests/*.test.ts"
  }
}
__CASE_FILE_END__
cat > 'src/queue.ts' <<'__CASE_FILE_END__'
const DAY_MS = 24 * 60 * 60 * 1000;

export interface Song {
  id: string;
  lastQueued: Date | null;
}

/** Return the songs that are due. A song queued in the last *windowDays* days is not due. */
export function dueSongs(songs: Song[], windowDays: number): Song[] {
  const cutoff = Date.now() - windowDays * DAY_MS;
  return songs.filter((song) => song.lastQueued === null || song.lastQueued.getTime() < cutoff);
}
__CASE_FILE_END__
cat > 'tests/queue.test.ts' <<'__CASE_FILE_END__'
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { dueSongs } from '../src/queue.ts';

test('a song that was never queued is due', () => {
  const song = { id: 'a1', lastQueued: null };
  assert.deepEqual(dueSongs([song], 7), [song]);
});
__CASE_FILE_END__
