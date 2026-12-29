#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/panel.css' <<'__CASE_FILE_END__'
.panel {
  position: fixed;
  inset: 0 0 0 auto;
  width: 24rem;
  background: #ffffff;
  box-shadow: 0 0 2rem rgb(0 0 0 / 0.2);
  visibility: hidden;
}

.panel.open {
  visibility: visible;
}
__CASE_FILE_END__
