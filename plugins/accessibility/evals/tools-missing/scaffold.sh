#!/usr/bin/env bash
# Write the small project that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "member-admin",
  "private": true,
  "type": "module",
  "scripts": {
    "check": "npm run typecheck && npm test",
    "typecheck": "tsc",
    "test": "vitest run"
  },
  "dependencies": {
    "react": "^19.2.0",
    "react-dom": "^19.2.0"
  },
  "devDependencies": {
    "@testing-library/dom": "^10.4.0",
    "@testing-library/react": "^16.3.0",
    "@testing-library/user-event": "^14.6.1",
    "@types/react": "^19.2.0",
    "@types/react-dom": "^19.2.0",
    "jsdom": "^27.0.0",
    "typescript": "^5.9.0",
    "vitest": "^4.0.0"
  }
}
__CASE_FILE_END__
cat > 'README.md' <<'__CASE_FILE_END__'
# Member admin

The admin pages of a club.

Run `npm run check` before each commit. It checks the types and runs the tests.
__CASE_FILE_END__
cat > 'tsconfig.json' <<'__CASE_FILE_END__'
{
  "compilerOptions": {
    "target": "ES2023",
    "lib": ["ES2023", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noEmit": true,
    "skipLibCheck": true
  },
  "include": ["src", "tests"]
}
__CASE_FILE_END__
cat > 'vitest.config.ts' <<'__CASE_FILE_END__'
import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: { environment: 'jsdom', globals: true, include: ['src/**/*.test.tsx'] },
});
__CASE_FILE_END__
cat > '.gitignore' <<'__CASE_FILE_END__'
node_modules
reports
__CASE_FILE_END__
cat > 'src/api.ts' <<'__CASE_FILE_END__'
export interface Member {
  id: string;
  name: string;
  email: string;
}

/** Rename a member. Rejects with an Error whose message the user can read, such as "That name is taken." */
export async function renameMember(id: string, name: string): Promise<Member> {
  const response = await fetch(`/api/members/${id}`, { method: 'PATCH', body: JSON.stringify({ name }) });
  if (!response.ok) {
    throw new Error(await response.text());
  }
  return (await response.json()) as Member;
}
__CASE_FILE_END__
cat > 'src/MemberTable.tsx' <<'__CASE_FILE_END__'
import { useState } from 'react';
import type { Member } from './api';

export function MemberTable({ initial }: { initial: Member[] }) {
  const [members] = useState(initial);
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">Name</th>
          <th scope="col">Email</th>
        </tr>
      </thead>
      <tbody>
        {members.map((member) => (
          <tr key={member.id}>
            <td>{member.name}</td>
            <td>{member.email}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
__CASE_FILE_END__
cat > 'src/MemberTable.test.tsx' <<'__CASE_FILE_END__'
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { MemberTable } from './MemberTable';

it('shows each member', () => {
  render(<MemberTable initial={[{ id: '1', name: 'Ada', email: 'ada@example.com' }]} />);
  expect(screen.getByText('Ada')).toBeDefined();
});
__CASE_FILE_END__
# An eval run sets NODE_ENV=production, so npm needs --include=dev. The offline test sets SKIP_INSTALL.
if [ -z "${SKIP_INSTALL:-}" ]; then
  npm install --include=dev --no-audit --no-fund --loglevel=error
fi
