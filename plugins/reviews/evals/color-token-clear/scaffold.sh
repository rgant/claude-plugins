#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
mkdir -p 'docs'
cat > 'docs/design-system.md' <<'__CASE_FILE_END__'
# Design system

`src/styles/theme.css` holds the tokens. Name each color, spacing and radius by
its token, so a theme change reaches every component. Older components still
carry raw values, and a separate ticket moves them.
__CASE_FILE_END__
mkdir -p 'src/components'
cat > 'src/components/Alert.css' <<'__CASE_FILE_END__'
.alert {
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-sm);
  color: var(--color-danger);
}
__CASE_FILE_END__
mkdir -p 'src/components'
cat > 'src/components/Alert.tsx' <<'__CASE_FILE_END__'
import './Alert.css';

export function Alert({ message }: { message: string }) {
  return <p className="alert" role="alert">{message}</p>;
}
__CASE_FILE_END__
mkdir -p 'src/components'
cat > 'src/components/Button.css' <<'__CASE_FILE_END__'
.button {
  padding: var(--space-2) var(--space-4);
  border-radius: var(--radius-sm);
  color: var(--color-surface);
  background: var(--color-text);
}
__CASE_FILE_END__
mkdir -p 'src/components'
cat > 'src/components/Button.tsx' <<'__CASE_FILE_END__'
import './Button.css';

export function Button({ label, onClick }: { label: string; onClick: () => void }) {
  return <button className="button" onClick={onClick}>{label}</button>;
}
__CASE_FILE_END__
mkdir -p 'src/components'
cat > 'src/components/Legacy.css' <<'__CASE_FILE_END__'
.legacyWarning {
  color: #c0392b;
  margin: 1rem;
}
__CASE_FILE_END__
mkdir -p 'src/styles'
cat > 'src/styles/theme.css' <<'__CASE_FILE_END__'
:root {
  --color-text: #1d1d1f;
  --color-danger: #c0392b;
  --color-surface: #ffffff;
  --space-2: .5rem;
  --space-4: 1rem;
  --radius-sm: .25rem;
}
__CASE_FILE_END__
