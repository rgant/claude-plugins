#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/ProjectCard.tsx' <<'__CASE_FILE_END__'
type Props = { name: string; onDelete: () => void };

export function ProjectCard({ name, onDelete }: Props) {
  return (
    <article className="card">
      <h2>{name}</h2>
      <button type="button" className="danger" onClick={onDelete}>
        Delete
      </button>
    </article>
  );
}
__CASE_FILE_END__
