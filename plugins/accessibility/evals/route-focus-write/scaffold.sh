#!/usr/bin/env bash
# Write the one file that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/App.tsx' <<'__CASE_FILE_END__'
const PAGES: Record<string, { title: string; body: string }> = {
  '/': { title: 'Home', body: 'Welcome to the garden planner.' },
  '/beds': { title: 'Beds', body: 'Your beds and what grows in them.' },
  '/calendar': { title: 'Calendar', body: 'What to sow this month.' },
};

export function App() {
  const page = PAGES[window.location.pathname] ?? PAGES['/'];
  return (
    <>
      <nav>
        <a href="/">Home</a>
        <a href="/beds">Beds</a>
        <a href="/calendar">Calendar</a>
      </nav>
      <main>
        <h1>{page.title}</h1>
        <p>{page.body}</p>
      </main>
    </>
  );
}
__CASE_FILE_END__
