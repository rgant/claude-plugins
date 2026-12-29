#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/LabelPicker.tsx' <<'__CASE_FILE_END__'
export type Label = { id: string; name: string; color: string };

type Props = { labels: Label[]; value: string; onChange: (id: string) => void };

export function LabelPicker({ labels, value, onChange }: Props) {
  return (
    <label>
      Label
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {labels.map((label) => (
          <option key={label.id} value={label.id}>
            {label.name}
          </option>
        ))}
      </select>
    </label>
  );
}
__CASE_FILE_END__
