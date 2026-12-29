#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/button.css' <<'__CASE_FILE_END__'
.button {
  padding: 0.5rem 1rem;
  border: 0;
  border-radius: 0.5rem;
  color: #ffffff;
  background: #3b3bb3;
}

.button:hover {
  background: #2f2f94;
}

.button:focus-visible {
  outline: 2px solid #000000;
  outline-offset: 2px;
}
__CASE_FILE_END__
