#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'site'
cat > 'site/navigate.js' <<'__CASE_FILE_END__'
// Every page of the docs site loads this script. Each page has the same header and footer, and its
// own <title> and <main>. Links in the sidebar are plain links to other pages.

const sidebar = document.querySelector('.sidebar');

function markCurrent() {
  for (const link of sidebar.querySelectorAll('a')) {
    link.classList.toggle('current', link.pathname === window.location.pathname);
  }
}

markCurrent();
__CASE_FILE_END__
