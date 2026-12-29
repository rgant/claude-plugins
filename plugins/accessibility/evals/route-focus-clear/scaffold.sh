#!/usr/bin/env bash
# Write the repository after the change into the empty workspace.
set -euo pipefail
mkdir -p 'src'
cat > 'src/router.ts' <<'__CASE_FILE_END__'
type Page = { title: string; render: () => string };

const main = document.querySelector('main')!;

export function start(pages: Record<string, Page>): void {
  const address = (): string => location.pathname + location.search;
  let shown = address();

  function show(moveFocus: boolean): void {
    const page = pages[location.pathname];
    if (!page) {
      location.reload();
      return;
    }
    main.innerHTML = page.render();
    shown = address();
    document.title = page.title;
    if (moveFocus) {
      main.tabIndex = -1;
      main.focus({ preventScroll: true });
    }
  }

  document.addEventListener('click', (event) => {
    const link = (event.target as Element).closest('a');
    const plain = event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
    if (!link || !plain || event.defaultPrevented || link.target || link.hasAttribute('download') || link.origin !== location.origin || link.hash || !pages[link.pathname]) {
      return;
    }
    event.preventDefault();
    history.pushState(null, '', link.href);
    show(true);
    window.scrollTo(0, 0);
  });
  window.addEventListener('popstate', () => {
    // A hash link also fires popstate, and it does not change the page.
    if (address() !== shown) {
      show(true);
    }
  });
  if (pages[location.pathname]) {
    show(false);
  }
}
__CASE_FILE_END__
