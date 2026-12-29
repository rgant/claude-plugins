#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/ResultsTable.tsx' <<'__CASE_FILE_END__'
type Result = { id: string; name: string; seconds: number; passed: boolean };

export function ResultsTable({ results }: { results: Result[] }) {
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">Test</th>
          <th scope="col">Seconds</th>
        </tr>
      </thead>
      <tbody>
        {results.map((result) => (
          <tr key={result.id}>
            <td>{result.name}</td>
            <td>{result.seconds.toFixed(1)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
__CASE_FILE_END__
