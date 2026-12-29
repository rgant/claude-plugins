#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/AccountPage.tsx' <<'__CASE_FILE_END__'
import { useState } from 'react';

const SECTIONS = ['Profile', 'Billing', 'Security'] as const;

export function AccountPage({ content }: { content: Record<(typeof SECTIONS)[number], string> }) {
  const [current, setCurrent] = useState<(typeof SECTIONS)[number]>('Profile');
  return (
    <main>
      <h1>Account</h1>
      <div className="row">
        {SECTIONS.map((section) => (
          <button key={section} type="button" onClick={() => setCurrent(section)}>
            {section}
          </button>
        ))}
      </div>
      <section>{content[current]}</section>
    </main>
  );
}
__CASE_FILE_END__
