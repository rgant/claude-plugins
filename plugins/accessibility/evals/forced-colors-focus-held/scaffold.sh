#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/text-field.scss' <<'__CASE_FILE_END__'
$accent: #0b6e4f;

.text-field {
  display: grid;
  gap: 0.25rem;

  input {
    padding: 0.5rem;
    border: 1px solid #767676;
    border-radius: 0.25rem;
    font: inherit;
  }
}
__CASE_FILE_END__
