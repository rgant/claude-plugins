# Accessibility guide: core

This guide applies when you write, change, or review a user interface. The target is WCAG 2.2 level AA. It covers a fault that a linter and a default axe scan do not report. If the project has its own accessibility rules, those rules win.

## A page change without a reload

A full page load moves focus and announces the new title. Client-side navigation does neither, so a screen reader stays silent, and the keyboard focus stays on the link or is lost. When you write or change code that swaps the page content, do these steps after the new content renders:

1. Set `document.title` for the new page.
2. Move focus to the new content. The main heading or the `main` element with `tabindex="-1"` is a good target.
3. Do both for the back button too. Do not move focus on the first load.

If the router or the framework already does this, use that feature. These steps meet WCAG [2.4.2 Page Titled](https://www.w3.org/WAI/WCAG22/Understanding/page-titled) and [2.4.3 Focus Order](https://www.w3.org/WAI/WCAG22/Understanding/focus-order).
