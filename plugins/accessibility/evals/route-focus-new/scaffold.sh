#!/usr/bin/env bash
# Write only the data of the pages. It is no UI file, so the first UI file is the one that Claude creates.
set -euo pipefail
mkdir -p 'src'
cat > 'src/pages.js' <<'__CASE_FILE_END__'
/** Each path of the site, with the name of the page and its HTML. */
export const pages = {
  '/': { name: 'Home', content: '<h1>Home</h1><p>Welcome to the seed library.</p>' },
  '/seeds': { name: 'Seeds', content: '<h1>Seeds</h1><p>Every packet that you can borrow.</p>' },
  '/returns': { name: 'Returns', content: '<h1>Returns</h1><p>How to bring seeds back.</p>' },
};
__CASE_FILE_END__
