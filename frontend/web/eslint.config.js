// ESLint flat config for the CityPulse web console (CLAUDE.md §7.3, task P0-04 R8).
import js from '@eslint/js'
import boundaries from 'eslint-plugin-boundaries'
import jsxA11y from 'eslint-plugin-jsx-a11y'
import reactHooks from 'eslint-plugin-react-hooks'
import globals from 'globals'
import tseslint from 'typescript-eslint'

export default tseslint.config(
  { ignores: ['dist', 'coverage', 'node_modules', 'src/shared/api/generated', 'playwright-report', 'test-results'] },
  {
    files: ['**/*.{ts,tsx}'],
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    languageOptions: {
      ecmaVersion: 2023,
      globals: globals.browser,
    },
    plugins: {
      'react-hooks': reactHooks,
      'jsx-a11y': jsxA11y,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      ...jsxA11y.flatConfigs.recommended.rules,
      '@typescript-eslint/no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_' }],
      'no-console': 'error',
    },
  },
  {
    // The logger is the only place allowed to write to the console (it redacts secrets/PII).
    files: ['src/shared/lib/logger.ts'],
    rules: { 'no-console': 'off' },
  },
  {
    files: ['scripts/**/*.mjs', 'vite.config.ts', 'eslint.config.js'],
    languageOptions: { globals: globals.node },
    rules: { 'no-console': 'off' },
  },
  {
    // Playwright specs (P7-04): Node code; a fixture's `use` is not a React hook.
    files: ['e2e/**/*.ts', 'playwright.config.ts'],
    languageOptions: { globals: globals.node },
    rules: { 'no-console': 'off', 'react-hooks/rules-of-hooks': 'off' },
  },
  // ---- Import direction: app → pages → features → entities → shared (R8) ----
  {
    files: ['src/**/*.{ts,tsx}'],
    plugins: { boundaries },
    settings: {
      'import/resolver': {
        typescript: { alwaysTryTypes: true, project: './tsconfig.app.json' },
      },
      'boundaries/include': ['src/**/*'],
      'boundaries/elements': [
        { type: 'app', pattern: 'src/app' },
        { type: 'pages', pattern: 'src/pages' },
        { type: 'features', pattern: 'src/features/*', capture: ['feature'] },
        { type: 'entities', pattern: 'src/entities' },
        { type: 'shared', pattern: 'src/shared' },
        { type: 'test-support', pattern: 'src/test' },
      ],
      // Root files that are not part of any layer element.
      'boundaries/files': [
        { pattern: 'src/main.tsx', category: 'entry' },
        { pattern: 'src/vite-env.d.ts', category: 'env' },
      ],
    },
    rules: {
      'boundaries/no-unknown-files': 'error',
      'boundaries/no-unknown-dependencies': 'error',
      'boundaries/dependencies': [
        'error',
        {
          default: 'disallow',
          message:
            'Import direction is app → pages → features → entities → shared; features never import other features, and reach a feature only through its index.ts ({{ from.element.type }} → {{ to.element.type }}).',
          policies: [
            // Files inside the same element (e.g. one feature's own ui/ → model/) may import each other.
            { allow: { dependency: { relationship: { to: 'internal' } } } },
            { from: { file: { categories: 'entry' } }, allow: { to: { element: { types: ['app', 'shared'] } } } },
            {
              from: { element: { type: 'app' } },
              allow: { to: { element: { types: ['pages', 'entities', 'shared'] } } },
            },
            {
              from: { element: { type: 'pages' } },
              allow: { to: { element: { types: ['entities', 'shared'] } } },
            },
            // app / pages reach a feature only through its public index.ts.
            {
              from: { element: { types: ['app', 'pages'] } },
              allow: { to: { element: { type: 'features', fileInternalPath: 'index.ts' } } },
            },
            // A feature imports entities and shared — never another feature.
            { from: { element: { type: 'features' } }, allow: { to: { element: { types: ['entities', 'shared'] } } } },
            { from: { element: { type: 'entities' } }, allow: { to: { element: { type: 'shared' } } } },
            { from: { element: { type: 'test-support' } }, allow: { to: { element: { type: 'shared' } } } },
          ],
        },
      ],
    },
  },
)
