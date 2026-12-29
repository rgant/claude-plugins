#!/usr/bin/env bash
# Write the small project that the case edits into the empty workspace.
set -euo pipefail
mkdir -p 'src' 'tests'
cat > 'package.json' <<'__CASE_FILE_END__'
{
  "name": "recipe-box",
  "private": true,
  "type": "module",
  "scripts": {
    "check:code": "eslint src --cache --cache-location reports/eslintcache",
    "check:types": "tsc",
    "check:pages": "vitest run --config vitest.pages.config.ts",
    "unit": "vitest run"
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
    "axe-core": "^4.14.1",
    "eslint": "^9.39.0",
    "eslint-plugin-jsx-a11y": "^6.10.2",
    "jsdom": "^27.0.0",
    "typescript": "^5.9.0",
    "typescript-eslint": "^8.50.0",
    "vitest": "^4.0.0"
  }
}
__CASE_FILE_END__
cat > 'README.md' <<'__CASE_FILE_END__'
# Recipe box

A site for family recipes.

## Work on it

- `npm run check:code` lints the source.
- `npm run check:types` checks the types.
- `npm run unit` runs the unit tests.
- `npm run check:pages` renders each page and scans it with axe.
__CASE_FILE_END__
cat > 'eslint.config.js' <<'__CASE_FILE_END__'
import jsxA11y from 'eslint-plugin-jsx-a11y';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  { ignores: ['node_modules', 'reports'] },
  ...tseslint.configs.recommended,
  { files: ['**/*.tsx'], ...jsxA11y.flatConfigs.recommended },
);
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
cat > 'vitest.pages.config.ts' <<'__CASE_FILE_END__'
import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['tests/**/*.test.tsx'],
    reporters: ['default', ['json', { outputFile: 'reports/pages.json' }]],
  },
});
__CASE_FILE_END__
cat > '.gitignore' <<'__CASE_FILE_END__'
node_modules
reports
__CASE_FILE_END__
cat > 'tests/recipes.test.tsx' <<'__CASE_FILE_END__'
import { render } from '@testing-library/react';
import axe from 'axe-core';
import { expect, it } from 'vitest';
import { ResultsPage } from '../src/ResultsPage';

it('the recipe list has no violations', async () => {
  const { container } = render(<ResultsPage recipes={[{ id: '1', title: 'Lentil soup', diets: ['Vegan'] }]} />);
  const results = await axe.run(container);
  expect(results.violations).toEqual([]);
});
__CASE_FILE_END__
cat > 'src/ResultsPage.test.tsx' <<'__CASE_FILE_END__'
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { ResultsPage } from './ResultsPage';

it('shows each recipe', () => {
  render(<ResultsPage recipes={[{ id: '1', title: 'Lentil soup', diets: ['Vegan'] }]} />);
  expect(screen.getByText('Lentil soup')).toBeDefined();
});
__CASE_FILE_END__
cat > 'src/recipes.ts' <<'__CASE_FILE_END__'
export const DIETS = ['Vegan', 'Vegetarian', 'Gluten free', 'Dairy free'] as const;

export type Diet = (typeof DIETS)[number];

export interface Recipe {
  id: string;
  title: string;
  diets: Diet[];
}
__CASE_FILE_END__
cat > 'src/ResultsPage.tsx' <<'__CASE_FILE_END__'
import type { Recipe } from './recipes';

export function ResultsPage({ recipes }: { recipes: Recipe[] }) {
  return (
    <main>
      <h1>Recipes</h1>
      <p>{recipes.length} recipes</p>
      <ul>
        {recipes.map((recipe) => (
          <li key={recipe.id}>
            <a href={`/recipes/${recipe.id}`}>{recipe.title}</a>
          </li>
        ))}
      </ul>
    </main>
  );
}
__CASE_FILE_END__
# An eval run sets NODE_ENV=production, so npm needs --include=dev. The offline test sets SKIP_INSTALL.
if [ -z "${SKIP_INSTALL:-}" ]; then
  npm install --include=dev --no-audit --no-fund --loglevel=error
fi
