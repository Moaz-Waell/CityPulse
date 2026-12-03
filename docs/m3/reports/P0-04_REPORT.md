# P0-04 — Completion Report

| Field | Value |
|---|---|
| Task | P0-04 — React web console scaffold, Design System base components, MapLibre map and web CI |
| Member | Zeyad Mohamed (`zeyadx911`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P0-04-web-scaffold` (see `git log` — code + report commits on top of `e9b5b6e`) |
| PR | not opened yet |
| Rebased on `origin/dev` at | `e9b5b6e` (feat(worker): CV spike + final worker image [P0-03]) |
| Overall status | ⚠️ Complete with open issues (all ACs met; see §6 for token/doc follow-ups) |

## 1. Summary
- Created `frontend/web`: Vite 8 + React 19.3 + TypeScript strict (`noUncheckedIndexedAccess`, `@/` alias), React Router 8, TanStack Query, Zustand, Tailwind v4, Radix primitives, Phosphor icons, react-i18next (en + ar), IBM Plex fonts bundled via `@fontsource`.
- Tailwind v4 is mapped to `tokens.css` with `@theme inline`. The default colour, spacing, type, radius, font, shadow and ease scales are reset, so only token-backed utilities exist (`p-7` or `bg-red-500` generate nothing).
  - Spacing is exactly the 13-step 4-pt scale.
  - Sizes that aren't on the scale are named theme variables (`w-rail` = 320 px, `min-w-console` = 1280 px).
- Wrote 12 `Cp*` base components, each with a test.
  - `CpStatusBadge` covers 12 civic + 7 emergency + 4 receipt states, showing icon + label + colour, with colours read from `--cp-status-*`.
  - `CpMapContainer` renders MapLibre with OpenFreeMap over Cairo, and the OSM attribution stays visible.
- Shared plumbing:
  - problem+json → `ProblemError`, fetch wrapper, retry policy (retries only when `retryable`), query keys.
  - `ConsoleSocket` skeleton: auth as the first frame, back-off, ping/pong.
  - Session store + `RequireRole`, map helpers, redacting logger, i18n.
- Import boundaries are enforced with `eslint-plugin-boundaries` v7. A raw-hex / arbitrary-value guard test allows arbitrary *variants* such as `data-[state=open]:`.
- CI: `web.yml` (job `web`) runs lint, typecheck, tests and build, plus a generated-API drift check and a check that `/_kit` stays out of the production bundle. `tokens.yml` (job `tokens`) runs `build_tokens.py --check`.

## 2. Files created / edited
All files are new. No existing file was edited.

| Path | Action | What changed |
|---|---|---|
| `frontend/web/package.json`, `package-lock.json`, `.nvmrc` (26), `.env.example`, `.gitignore` | created | Exact-pinned dependencies (see §5 #1), scripts `dev/build/preview/lint/typecheck/test/gen:api` |
| `frontend/web/index.html` | created | Root document + pre-paint theme script (prevents a light flash on `/dispatcher`) |
| `frontend/web/vite.config.ts` | created | Port 5173; `/api` and `/ws` (ws) proxied to `:8080`; `@/` alias; Vitest config; ES-module workers |
| `frontend/web/tsconfig.json`, `tsconfig.app.json`, `tsconfig.node.json` | created | Strict + `noUncheckedIndexedAccess`, project references |
| `frontend/web/eslint.config.js` | created | typescript-eslint, react-hooks, jsx-a11y, boundaries v7 policies (R8), `no-console` (logger excepted) |
| `frontend/web/scripts/gen-api.mjs` | created | `openapi-typescript` over `docs/api/openapi-*.json` → `src/shared/api/generated/`; exits 0 with a message if none exist |
| `frontend/web/src/main.tsx`, `src/vite-env.d.ts` | created | Entry (fonts, CSS, i18n), env typings |
| `frontend/web/src/app/{App,providers,router}.tsx`, `src/app/layouts/ConsoleLayout.tsx` | created | Providers (Query, Tooltip, Toaster), routes, per-route theme sync, console header with nav + theme toggle |
| `frontend/web/src/pages/{Login,DispatcherConsole,CivicMap,Triage,Disputes,Analytics,Admin,Kit}Page.tsx`, `PageHeader.tsx` | created | Placeholders built from real components; `/_kit` dev-only |
| `frontend/web/src/features/{auth-login,emergency-live,civic-map,civic-triage,disputes-review,analytics,admin-config}/index.ts` | created | Empty public APIs |
| `frontend/web/src/entities/{ticket,emergency,workOrder,crew,rating}.ts`, `entities.test.ts` | created | SAD Table 1.3/1.4 states + transition tables, receipt states, branches/priorities, call statuses, seq rule, work-order actions, rating 1–5 |
| `frontend/web/src/shared/design-system/{index.css,index.ts,theme.ts,theme.test.ts,statusVocabulary.ts,guard.ts,guard.test.ts}` | created | Tailwind theme mapping, theme store, §3 vocabulary, token guard |
| `frontend/web/src/shared/design-system/components/Cp*.tsx` (12) + `Cp*.test.tsx` (12) + `cn.ts` | created | CpButton, CpStatusBadge, CpPriorityChip, CpBranchTag, CpKpiTile, CpEmptyState, CpSkeleton, CpDialog, CpDrawer, CpToast, CpDataTable, CpMapContainer |
| `frontend/web/src/shared/api/{http,problem,queryClient,queryKeys}.ts`, `http.test.ts`, `problem.test.ts`, `generated/openapi-{civic,emergency,identity}.ts` | created | R4 API layer; generated types committed |
| `frontend/web/src/shared/realtime/consoleSocket.ts` + test | created | `/ws/emergency/console` client skeleton (SAD Table 4.7 frames + `call.updated`) |
| `frontend/web/src/shared/auth/{session.ts,RequireRole.tsx}` + test | created | Zustand session store (memory only), role guard |
| `frontend/web/src/shared/map/{maplibre.ts,layers.ts,worker.ts}` | created | Style URL/initial view/attribution, token-resolving colour helpers for layers, MapLibre worker registration |
| `frontend/web/src/shared/call/README.md` | created | ADR-011 placeholder, no code |
| `frontend/web/src/shared/lib/{format,geo,logger}.ts`, `logger.test.ts` | created | Formatting, haversine/Cairo, redacting logger |
| `frontend/web/src/shared/i18n/{index.ts,en.json,ar.json,i18n.test.ts}` | created | English first, Arabic with identical keys, RTL switch |
| `frontend/web/src/test/setup.ts` | created | jest-dom, cleanup, i18n |
| `.github/workflows/web.yml` | created | Job `web` |
| `.github/workflows/tokens.yml` | created | Job `tokens` |
| `docs/m3/reports/P0-04_REPORT.md`, `docs/m3/reports/assets/P0-04-{kit-light,kit-dark,map}.png`, `P0-04-overlays-{light,dark}-{dialog,drawer}.png` | created | This report + screenshots |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| none | All new files are under `frontend/web/**` or are the two workflows / report files the task names. Extra helper files inside the fence: `guard.ts`, `statusVocabulary.ts`, `components/cn.ts`, `map/worker.ts`, `pages/PageHeader.tsx`, `scripts/gen-api.mjs`, `src/test/setup.ts`. Nothing in `compose*`, `infra/**`, `Makefile`, `backend/**`, `frontend/mobile/**`, `frontend/design-tokens/*` or `tokens.css` was touched. |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `rm -rf node_modules dist && npm ci && npm run lint && npm run typecheck && npm test -- --run && npm run build` all pass (§4) |
| AC2 | ✅ | `src/features/analytics/probe.ts` importing `@/features/civic-map/ui/TicketMap`, `@/features/civic-map` and `../civic-map/ui/TicketMap` → 3× `boundaries/dependencies` errors, lint exit 1 (output in §4). Reverted. Also checked: page → deep feature file fails, page → feature `index.ts` passes, shared → entities fails, `main.tsx` → pages fails |
| AC3 | ✅ | `className="px-6 text-[#ff0000]"` in `TriagePage.tsx` → `guard.test.ts` fails on that file with `raw-hex` and `arbitrary-value` (`text-[#ff0000]`). Reverted. Unit cases show `data-[state=open]:opacity-100`, `aria-[…]:`, `group-data-[…]:`, `peer-data-[…]:`, `supports-[…]:` and `[&>svg]:` pass, while `w-[320px]`, `p-[13px]`, `bg-[var(--x)]`, `w-(--x)` and `[mask-type:luminance]` fail |
| AC4 | ✅ | `docs/m3/reports/assets/P0-04-kit-light.png`, `P0-04-kit-dark.png`: all button variants (incl. loading/dense/disabled), 12 + 7 + 4 status badges, P1–P3, 4 branch tags, KPI tiles, 40 px and 32 px tables, empty state, skeleton, dialog/drawer/toast triggers; the map is in the same page below the panels. Dialog, drawer and toast are shown **open** in `P0-04-overlays-light-dialog.png`, `-light-drawer.png`, `-dark-dialog.png` and `-dark-drawer.png` (dark = header toggle, because Radix portals follow `<html data-theme>`, which is correct in the real app). **Computed row heights on `/_kit` (`getComputedStyle(tr).height` and `getBoundingClientRect().height`): default table 40px/40/40 rows in light and dark; compact table 32px/32/32 in light and dark.** |
| AC5 | ✅ | Browser, empty localStorage: `/dispatcher` → `data-theme="dark"`, `/triage` → `light`. Toggle on `/triage` → `dark`, stored `cp.theme.manager=dark`; full page reload of `/triage` → still `dark`; `/dispatcher` unaffected (`dark` default, no `cp.theme.dispatcher` key). Also covered by `theme.test.ts` (incl. a throwing localStorage) |
| AC6 | ✅ | `docs/m3/reports/assets/P0-04-map.png`: OpenFreeMap liberty tiles over Cairo at zoom 11; attribution control text `© OpenStreetMap contributors \| OpenFreeMap © OpenMapTiles Data from OpenStreetMap`, expanded (`compact={false}`) |
| AC7 | ✅ | `src/shared/api/problem.test.ts` › "parses the CLAUDE.md §5 example into a typed ProblemError" (exact body; `extras = {distance_m: 63.4}`, `traceId`, `retryable: false`) |
| AC8 | ✅ | Hex grep prints `NO_RAW_HEX`; `guard.test.ts` scans every `src/**/*.{ts,tsx,css}` except `tokens.css` and `generated/`. **Network tab (Chrome, dev server, `/dispatcher` and `/_kit`):** fonts load only from `http://localhost:5173/node_modules/@fontsource/ibm-plex-sans/files/*.woff2` (and the Arabic/Mono equivalents); a filter on `fonts.g` returned **0 requests**, so nothing goes to `fonts.googleapis.com`. The production build emits the fonts into `dist/assets/` (64 `.woff`/`.woff2` files) and `grep -r fonts.googleapis dist` finds nothing |
| AC9 | ✅ | §4 |

## 4. Verification commands — real results
Run on Windows 11, Node 26.14.0, npm 11.21.3, after `rm -rf node_modules dist`, on the branch rebased onto `origin/dev` @ `e9b5b6e`.
```text
cd frontend/web
npm ci                      → added packages, "found 0 vulnerabilities"
npm run lint                → eslint . --max-warnings 0 — no output, exit 0
npm run typecheck           → tsc -b --noEmit — no output, exit 0
npm test -- --run           → Test Files 21 passed (21) · Tests 203 passed (203)
npm run build               → ✓ built in 1.23s (emits dist/assets/maplibre-gl-worker-*.js; chunk-size warning, see §6 #5)
grep -rEn "#[0-9a-fA-F]{3,8}\b" src --include=*.tsx --include=*.ts | grep -v tokens.css || echo "NO_RAW_HEX"
                            → NO_RAW_HEX
npm run gen:api && git diff --exit-code src/shared/api/generated   → no diff (GENERATED_UP_TO_DATE)
grep -rq "CpDataTable · 32 px" dist                                   → not found (/_kit excluded from prod)
npm run dev                 → Vite on http://localhost:5173; /_kit, /dispatcher, /triage checked in Chrome; screenshots taken (§3)
cd ../.. && py frontend/design-tokens/build_tokens.py --check && echo TOKENS_OK
                            → TOKENS_OK
```
AC2 output (deliberate violation, then reverted):
```text
src\features\analytics\probe.ts
  1:27  error  Import direction is app → pages → features → entities → shared; features never import other features, and reach a feature only through its index.ts (features → features)  boundaries/dependencies
  2:27  error  … (features → features)  boundaries/dependencies
  3:33  error  … (features → features)  boundaries/dependencies
✖ 3 problems (3 errors, 0 warnings)      lint exit: 1
```
AC3 output (deliberate violation, then reverted):
```text
FAIL  src/shared/design-system/guard.test.ts > src/ has no raw hex and no Tailwind arbitrary values (AC3, AC8) > /src/pages/TriagePage.tsx
+     "kind": "raw-hex",
+     "kind": "arbitrary-value",
+     "text": "text-[#ff0000]",
Tests  1 failed | 99 passed (100)
```

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Latest `typescript` (7.0.2) and `eslint` (10.16) can't be used | `typescript-eslint@8.74` peers on `typescript <6.1`, and `openapi-typescript@7.13` on `^5.x`. `eslint-plugin-jsx-a11y@6.10.2` (required by R1) peers on `eslint ≤9` | Pinned **TypeScript 5.9.3** and **ESLint 9.39.5** (+ `@eslint/js` 9.39.5). npm prints a "no longer supported" deprecation notice for ESLint 9.39.5; see §6 #6 |
| 2 | Linux lockfile binaries | Concern that a Windows-generated lockfile lacks Linux optional deps | Every `*-win32-x64*` package in `package-lock.json` has `linux-x64-gnu` and `-musl` siblings: `@rolldown/binding-*` (Vite 8 uses rolldown, not rollup), `@tailwindcss/oxide-*`, `lightningcss-*` and `@unrs/resolver-binding-*`. **No regeneration was needed.** I could not run the job in a `node:26` Linux container because Docker Desktop was not running. Instead I ran the full `web.yml` step list (`npm ci`, `gen:api` + `git diff --exit-code`, lint, typecheck, tests, build, `/_kit` exclusion) from a **fresh `git clone` of the branch** in a scratch folder: all green, 203 tests |
| 3 | eslint-plugin-boundaries v7 config | v7 deprecated `element-types`/`entry-point`, `mode`, `rules` and string selectors | Used the v7 `boundaries/dependencies` policies with object selectors; the entry-point rule is a policy `to: { element: { type: 'features', fileInternalPath: 'index.ts' } }`; root files are classified through `boundaries/files`. AC2 is verified with both `@/` and relative imports |
| 4 | Map rendered blank in the dev server ("Worker failed to load") | maplibre-gl v6 finds its worker with `new URL('./maplibre-gl-worker.mjs', import.meta.url)`. Vite's dependency pre-bundling moves the module, and the production build did not emit the worker at all | `src/shared/map/worker.ts` imports the worker with Vite `?worker&url` (bundled as an ES-module worker, `worker.format: 'es'`) and calls MapLibre's public `setWorkerUrl()`. The build now emits `maplibre-gl-worker-*.js` and tiles render |
| 5 | The custom "© OpenStreetMap contributors" text was nearly invisible in dark mode | Attribution text inherits the dark-theme body colour while MapLibre draws a light chip | `.maplibregl-ctrl-attrib { color: var(--cp-ink-900) }` |
| 6 | `/dispatcher` showed light for one frame before switching to dark | `<html data-theme>` was applied in a React effect | Small pre-paint script in `index.html` (same keys/defaults as `theme.ts`) |
| 7 | Guard false positives / Node types | A test title contained the AC3 sample (matched the Verification grep). The guard test used `node:fs`, which the app tsconfig doesn't type | The sample is built at runtime; the guard test reads sources with `import.meta.glob(…, { query: '?raw' })` |
| 8 | Dialog/drawer scrim washed the page light in dark mode | The overlay used `bg-text`, which is a light colour in dark mode | New theme colour `scrim` = `--cp-ink-950` in both modes (`bg-scrim opacity-40`) |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Work-order status:** SAD Table 3.16 names only `ACTIVE` (partial unique index) | `WorkOrderStatus = 'ACTIVE'` only, with a comment that the full list comes from the civic backend task; crew progress uses ticket states `EN_ROUTE` / `IN_PROGRESS` | Civic backend task (P1) defines the enum; extend `entities/workOrder.ts` then |
| 2 | **Receipt status tokens have no dark-mode values** (`--cp-status-receipt-*` are not overridden under `[data-theme="dark"]`) | Receipt badges render as bright light-mode pills on the dark panel (visible in `P0-04-kit-dark.png`). Readable, but inconsistent with the other badges | Architect: add `receipt` dark pairs to `design-tokens.json` and regenerate (I did not edit tokens, per the scope fence) |
| 3 | `RequireRole` is built and tested but **not wrapped around routes** | Without real sign-in (P1-03) a guard would make every console page unreachable, including `/_kit` and the AC5 checks | P1-03 wraps `/dispatcher` (DISPATCHER) and the manager pages (MANAGER), one line each in `router.tsx` |
| 4 | Doc conflicts (task prompt/ADR followed; docs not edited) | Docs disagree with what was built | Architect to fix: (a) `DESIGN_SYSTEM.md` §7 still says "Mapbox light-v11 / dark-v11" — ADR-012 replaces it with OpenFreeMap + MapLibre; (b) kickoff plan §2.3 lists `shared/call/webrtcCall.ts` — the task asks for `call/README.md` only (code comes in P4-04); (c) kickoff §2.3 typo `lib/forlibre.ts` → `lib/format.ts`; (d) `DESIGN_SYSTEM.md` §4 says web fonts live in `public/fonts/` — the task allows `@fontsource`, which bundles them (with `font-display: swap`) |
| 5 | Production bundle: one ~1.7 MB JS chunk (MapLibre included) | Vite prints a chunk-size warning; slower first load of `/login` | When real pages land, lazy-load map routes (`React.lazy`) so MapLibre is a separate chunk |
| 6 | ESLint 9.39.5 is flagged "no longer supported" by npm | No functional impact | Move to ESLint 10 once `eslint-plugin-jsx-a11y` supports it |
| 7 | Dark-mode basemap | `mapStyleFor('dark')` returns the same liberty style, as the task allows | Pick an OpenFreeMap dark style later (one-line change in `shared/map/maplibre.ts`) |
| 8 | `CpErrorState`, `CpAlertQueueRow`, `CpMapPin` and the signal-lost overlay are not built | Not in R3's list | Later feature tasks (P3-04, P6-02) |
| 9 | `tokens.css` has no `[data-theme="light"]` rule (light values live only on `:root`) | A light subtree inside a dark page stays dark. On `/_kit`, if the header toggle is set to dark, the "Light" panel also renders dark. The app itself always themes `<html>`, so real screens are unaffected | Token generator: emit `:root, [data-theme="light"] { … }` for the semantic/status values (architect, `build_tokens.py`) |

## 7. Manual human steps needed
- [ ] `cd frontend/web && npm ci` once per clone (Node 26, see `.nvmrc`).
- [ ] Map tiles need internet access (OpenFreeMap); no token or account.
- [ ] If `web` / `tokens` become required status checks, note that both use `paths:` filters (same pattern as `backend.yml`). A PR that doesn't touch those paths won't run them.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 — no endpoints are called yet. Entity states follow SAD Tables 1.3/1.4; WebSocket frame shapes follow Table 4.7 + ADR-011 `call.updated`; rating fields `speed_rating` / `quality_rating` follow POST `/tickets/{id}/confirmation`. Nothing was invented; the one gap is in §6 #1
- [x] eslint boundaries pass, and a deliberate violation fails (AC2)
- [x] No secrets or PII in code, logs, fixtures or commits. The logger redacts JWTs, bearer tokens, phone numbers, presigned signatures and SDP/ICE keys. Tokens stay in memory only. `.env.example` holds public values only
- [x] OpenAPI types generated from `docs/api/*.json` and committed; CI checks they're up to date
- [x] Design System tokens only: no raw hex, no arbitrary values, enforced by `guard.test.ts`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Add dark-mode `receipt` status pairs to the token file | §6 #2 | `design-tokens.json`, `DESIGN_SYSTEM.md` §3.1 |
| `build_tokens.py`: emit light values for `[data-theme="light"]` as well as `:root` | §6 #9 — allows a light panel inside a dark page | `frontend/design-tokens/build_tokens.py`, `tokens.css` |
| Replace the Mapbox basemap line with OpenFreeMap / MapLibre | Already decided in ADR-012; doc not updated | `DESIGN_SYSTEM.md` §7 |
| Fix the kickoff tree (`call/README.md` until P4-04; `format.ts`) | §6 #4 | `docs/m3/M3_Kickoff_Plan.md` §2.3 |
| No ADR needed for TS 5.9 / ESLint 9 | Same tools as planned (CLAUDE.md §2 pins no TS/ESLint version); the newest majors can't be used because of peer ranges | — |

## 10. Notes for the next task / reviewer
- Use theme utilities only: `bg-surface`, `text-text-muted`, `p-4` (16 px), `h-10` (40 px), `rounded-md`, `text-label`, `shadow-e2`, `duration-fast`, `tnum`. Add a named theme variable in `index.css` for any new fixed size (for example `--container-rail`). Never use `w-[…]`.
- Status colours: use `statusVocabulary.ts` (CSS variable names), not hex. For map layers, resolve tokens with `shared/map/layers.ts` → `resolveTokenColor()`.
- New features export only from their `index.ts`. Pages compose features. A feature importing another feature fails lint.
- `/_kit` is the living component gallery (dev only). Add new base components there. Keep the header theme on light when comparing the two panels (§6 #9).
- Modal scrims use `bg-scrim`, never `bg-text`.
- `ConsoleSocket` and the seq rule (`entities/emergency.ts` → `isNewerSeq`) are ready for P3-04's Zustand live store.
