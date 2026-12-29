#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/MemberList.tsx' <<'__CASE_FILE_END__'
type Member = { id: string; name: string };

export function MemberList({ members, open }: { members: Member[]; open: (id: string) => void }) {
  return (
    <ul className="members">
      {members.map((member) => (
        <li key={member.id}>
          <span>{member.name}</span>
          <button type="button" onClick={() => open(member.id)}>
            View profile
          </button>
        </li>
      ))}
    </ul>
  );
}
__CASE_FILE_END__
