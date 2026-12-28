#!/bin/sh
# Stop hook. Formats each uncommitted file with dprint once Claude finishes its turn, so a format
# never lands between two edits that the main session makes in one turn. A background subagent can
# still be at work then. dprint.jsonc picks the file types and the excludes.
#
# A file that holds a conflict marker is left alone, because dprint makes a `=======` line into a
# Markdown heading underline, and the hunk then no longer resolves. `dprint fmt --dirty` formats such
# a file too, so this script builds the list itself.
set -eu

if ! command -v dprint >/dev/null 2>&1; then
  echo 'format-on-stop: dprint is not on PATH, so no file was formatted. See https://dprint.dev/install/.' >&2
  exit 1
fi

# Run from the root of the repo that holds this script. The shell's working folder can be in another
# repo, such as an added working directory, and dprint must not touch that repo. The root is a plain
# assignment first, because `set -e` ignores a failed substitution in the arguments of `cd`.
cd "$(dirname "$0")"
root=$(git rev-parse --show-toplevel)
cd "$root"

# `-z` keeps git from quoting a name that is not ASCII. dprint reads one path on each line.
{
  git diff -z --name-only --diff-filter=d
  git diff -z --name-only --cached --diff-filter=d
  git ls-files -z --others --exclude-standard
} | tr '\0' '\n' | sort -u | while IFS= read -r file; do
  if [ -f "$file" ] && ! grep -qE '^(<<<<<<<|>>>>>>>)( |$)' -- "$file"; then
    printf '%s\n' "$file"
  fi
done | dprint fmt --stdin-files --allow-no-files >&2
