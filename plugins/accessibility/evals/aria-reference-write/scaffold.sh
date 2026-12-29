#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/PasswordField.tsx' <<'__CASE_FILE_END__'
import { useState } from 'react';

export function PasswordField({ onChange }: { onChange: (value: string) => void }) {
  const [value, setValue] = useState('');
  const [touched, setTouched] = useState(false);
  const tooShort = touched && value.length < 12;
  return (
    <div className="field">
      <label htmlFor="password">Password</label>
      <input
        id="password"
        type="password"
        value={value}
        aria-invalid={tooShort}
        onBlur={() => setTouched(true)}
        onChange={(event) => {
          setValue(event.target.value);
          onChange(event.target.value);
        }}
      />
    </div>
  );
}
__CASE_FILE_END__
