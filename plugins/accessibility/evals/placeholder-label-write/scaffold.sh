#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/Footer.tsx' <<'__CASE_FILE_END__'
export function Footer({ subscribe }: { subscribe: (email: string) => void }) {
  return (
    <footer className="footer">
      <span>© Fernhill Books</span>
      <nav>
        <a href="/shipping">Shipping</a>
        <a href="/returns">Returns</a>
      </nav>
    </footer>
  );
}
__CASE_FILE_END__
