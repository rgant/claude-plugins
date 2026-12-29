#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/ProfileForm.tsx' <<'__CASE_FILE_END__'
import { useState } from 'react';

export function ProfileForm({ save }: { save: (name: string) => Promise<void> }) {
  const [name, setName] = useState('');
  return (
    <form
      onSubmit={async (event) => {
        event.preventDefault();
        await save(name);
      }}
    >
      <label htmlFor="name">Name</label>
      <input id="name" value={name} onChange={(event) => setName(event.target.value)} />
      <button type="submit">Save</button>
    </form>
  );
}
__CASE_FILE_END__
