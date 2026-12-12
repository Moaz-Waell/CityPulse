# P6-03 — Completion Report

| Field | Value |
|---|---|
| Task | P6-03 — Web console admin: admin layout + Departments, Categories and Zones (map polygon editor) screens |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P6-03-web-admin-config` @ `c5c35e0` (code: `0bef37b` feat + `c5c35e0` fix) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/64 |
| Rebased on `origin/dev` at | `5694c9a` (P6-01 live check, #63) — `dev` had not moved since the branch was created |
| Overall status | ✅ Complete — offline checks green; live rows AC2–AC5 passed (Moaz, 2026-12-12, §4b) |

## 1. Summary
- `/admin` now opens an **admin layout**: an "Administration" header, a sub-navigation built from `pages/admin/adminNav.ts`, and child routes from `pages/admin/adminRoutes.tsx`. `/admin` redirects to `/admin/departments`. The guard is the existing MANAGER `/admin` entry, and deep links like `/admin/zones` use the same guard. The `AdminPage` placeholder and the `pages.admin.*` keys are gone.
- **Departments** and **Categories** screens: `CpDataTable` lists with create and edit dialogs (the code is read-only after create) and an Active switch. Deactivating asks for confirmation and says what it hides. Reactivating needs no confirmation. Categories read `GET /categories?include_inactive=true` and show names with `categoryLabel` (by code, falling back to the API name). Inactive departments are marked "(inactive)" in the table and in the select. A new category shows the QA 5.5 toast "Category added. Citizens see it within a minute."
- **Zones** screen: a table plus an overview map (active outlines solid `primary`, inactive dashed `text-muted`; "Show on map" fits and fills the zone). Zones are created and edited in a wide dialog with the new shared **`CpPolygonEditor`**, built on MapLibre sources and layers with no draw plugin. It supports click-to-add, vertex drag, Undo/Backspace, Close shape (or a click on the first vertex), Clear, and "Paste GeoJSON". Before sending, the client checks the §21.1 rules and looks for edges that cross. The body carries one closed ring with 6-decimal coordinates.
- **Error handling (R5):** `409 CODE_ALREADY_EXISTS` shows "This code is already used." under the code field, and `422 INVALID_GEOMETRY` shows "The shape is not valid…" under the map. Each `422 VALIDATION_FAILED` `errors[].field` message appears under its own field. A `404` closes the dialog, reloads the list and shows a toast. `503`/`429` follow the §18 wait rule ("Wait N s", submit disabled). When offline, the dialog stays open with the values. PATCH bodies hold only the fields that changed: never `null`, never `code`, and Save is disabled when nothing changed.
- No new npm dependency. Only the generated API types are used.

## 2. Files created / edited
All web paths are under `frontend/web/src/`.

| Path | Action | What changed |
|---|---|---|
| `pages/admin/AdminLayout.tsx` + `.test.tsx` | created | Header, sub-navigation (`NavLink`, `aria-current="page"`, logical CSS), `<Outlet/>` |
| `pages/admin/adminNav.ts` | created | `ADMIN_NAV` (departments, categories, zones) |
| `pages/admin/adminRoutes.tsx` | created | `adminChildren`: index → `departments`, then the 3 pages |
| `pages/admin/{Departments,Categories,Zones}Page.tsx` + tests | created | Each page renders its feature screen |
| `pages/AdminPage.tsx` | deleted | Placeholder removed |
| `app/router.tsx` | edited | `/admin` = guarded `AdminLayout` with `children: adminChildren` (guard unchanged) |
| `app/router.test.tsx` | edited | New `admin routes (P6-03)` block (redirect; DISPATCHER and signed-out on `/admin` and `/admin/zones`) |
| `features/admin-config/index.ts` | edited | Exports `DepartmentsTable`, `CategoriesTable`, `ZonesTable` |
| `features/admin-config/api/{adminConfigApi,queries}.ts` | created | GET/POST/PATCH calls with the generated types; queries, mutations and invalidation |
| `features/admin-config/model/{validators,polygon,geojson,patch,problems}.ts` + `model.test.ts` | created | Pure helpers: code/name/SLA/sort checks, polygon rules + crossing check, ring builder, paste parser, PATCH diff, problem → field mapping |
| `features/admin-config/ui/*` | created | `DepartmentsTable`/`DepartmentDialog`, `CategoriesTable`/`CategoryDialog`, `ZonesTable`/`ZoneDialog`/`ZonesOverviewMap`, `ActiveSwitch`, `ConfirmDeactivateDialog`, `FormBits`, `useConfigProblem`, `useActiveToggle`, `messages` + 3 test files |
| `features/admin-config/test/{fixtures.ts,render.tsx,mapStub.tsx}` | created | Demo fixtures (the exact P6-01 problem bodies), fetch-mock and render helpers, a `react-map-gl` stub that can be clicked |
| `shared/design-system/components/CpPolygonEditor.tsx` + `.test.tsx` | created | DS §6 `CpPolygonEditor` |
| `shared/i18n/en.json`, `ar.json` | edited | One `admin.*` block appended to each; `pages.admin.*` removed; no other key touched |
| `docs/m3/reports/P6-03_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `frontend/web/src/shared/api/queryKeys.ts` | One line: `departments: () => ['civic', 'departments'] as const`. You asked for this so P6-06's crew dialog uses the same key. |
| `frontend/web/src/shared/design-system/index.ts` | One line: `export * from './components/CpPolygonEditor'`, the barrel export for the new DS component |
| `frontend/web/src/app/router.test.tsx` | Appended the R7 router tests (`/admin` → `/admin/departments`; a DISPATCHER on `/admin/zones`). Existing tests unchanged. |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `npm run lint` 0 problems · `npm run typecheck` clean · `npm test -- --run` 54 files / 726 tests passed · `npm run build` ✓. Only generated types are used (`gen:api` gives no diff). R7 tests are listed in §5b. |
| AC2 | ✅ | §4b: visible to Sara 17.9 s after create; duplicate code shows "This code is already used." |
| AC3 | ✅ | §4b: 5-point zone saved and outlined; bow-tie not sent; figure-8 → `422 INVALID_GEOMETRY` message. Offline: `ZonesTable.test` "draws 5 points…", "a bow-tie…", "a pasted shape the server rejects…" |
| AC4 | ✅ | §4b: gone for Sara 56.8 s after deactivate; reactivated without a confirm |
| AC5 | ✅ | `docs/m3/reports/assets/P6-03-{departments,categories,zone-editor,categories-ar}.png` (demo data only) |
| AC6 | ✅ | PR #64: `web`, `agent-docs`, `protected-docs`, `no-ai-attribution` all green (§4); report written |

## 4. Verification commands — real results
```text
cd frontend/web
npm ci                     → found 0 vulnerabilities
npm run gen:api            → wrote openapi-{civic,emergency,identity}.ts; git status: no change
npm run lint               → eslint . --max-warnings 0   (no problems)
npm run typecheck          → tsc -b --noEmit              (no errors)
npm test -- --run          → Test Files  54 passed (54)
                             Tests  726 passed (726)
npm run build              → ✓ built in 1.52s
                             dist/assets/index-*.js ≈ 2,029 kB │ gzip ≈ 574 kB
                             (!) Some chunks are larger than 500 kB  (known MapLibre limit, architecture §18)
```
Docker was not started (8 GB rule, D-M3-22). CI's `web` job runs the same four commands plus a `gen:api` staleness check and the `/_kit` exclusion check; both pass locally (`gen:api` gives no diff).

**PR CI (#64, after the push of `ae14f13`):** `web` ✅ (1m1s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ · `Graphify` skipped (third-party app, not a repo check).
Run: https://github.com/Moaz-Waell/CityPulse/actions/runs/48999188626 (web), https://github.com/Moaz-Waell/CityPulse/actions/runs/48999188556 (repo checks).

### 4b. Live verification by proxy (D-M3-22)
Run as Mona (`npm run dev` → http://localhost:5173) against `docker compose up -d --build && make smoke`.

**Run 2026-12-12 on `27830d1`** (code `c5c35e0`), on a fresh stack (`make reset` + `make smoke`). The browser was driven with Playwright (Chromium, 1440 × 900). Times are UTC. Sara's `GET http://localhost:8080/api/civic/categories` was polled about every 2 s with her own token, so the "seen" times are accurate to about 2 s.

| Step | Run by | Result | Evidence |
|---|---|---|---|
| AC2 a — `/admin` opens `/admin/departments`; create department `PARKS_MAINT` "Parks Maintenance" → toast, row appears | Moaz | ✅ Pass | `/admin` → `/admin/departments`. POST `201`, toast "Department Parks Maintenance added.", row `PARKS_MAINT` listed. `assets/P6-03-departments.png` |
| AC2 b — create category `PARKS_MAINT_TREES` "Fallen trees" under Parks Maintenance, SLA 48 → toast "Category added. Citizens see it within a minute." (note the time) | Moaz | ✅ Pass | Create clicked 17:00:02.229Z, `201` at 17:00:02.312Z (`sla_hours: 48`, `sort_order: 6`). Toast "Category added. Citizens see it within a minute." `assets/P6-03-categories.png` |
| AC2 c — `GET /api/civic/categories` with Sara's token (or the app) lists it within 60 s (timestamps of create and first appearance) | Moaz | ✅ Pass — **17.9 s** (limit 60 s) | Not in the list before the create (5 categories). Created 17:00:02.312Z → first seen 17:00:20.212Z (6 categories) |
| AC2 d — create `PARKS_MAINT` again → "This code is already used." under the code field | Moaz | ✅ Pass | `409 CODE_ALREADY_EXISTS`; "This code is already used." directly under the code field (`aria-invalid="true"`), dialog stays open |
| AC3 a — New zone: click 5 points around Tahrir Square, Close shape, Create → outline on the overview map | Moaz | ✅ Pass | Zone "Tahrir Square": 5 map clicks (one point then dragged, see below) → `201`. The ring sent has 6 positions, closed, 6 decimals, lng 31.232479–31.238058, lat 30.042733–30.046634. The outline shows on the overview map, and "Show on map" fits and fills it. `assets/P6-03-zone-editor.png` |
| AC3 b — bow-tie (4 clicks in crossing order, Close shape) → orange outline + "The edges cross. Move a point."; Create sends nothing (Network tab) | Moaz | ✅ Pass | 4 clicks in crossing order → orange outline + "The edges cross. Move a point." No write request in the 3 s after Create; the only zones POST in the network log at that point was the AC3 a one |
| AC3 c — Paste GeoJSON (sample below) → Create → server `422 INVALID_GEOMETRY` → "The shape is not valid. Check that the edges do not cross." under the map | Moaz | ✅ Pass | No client warning; POST → `422` `application/problem+json`, `code: INVALID_GEOMETRY`, `errors[0].field: boundary` → "The shape is not valid. Check that the edges do not cross." under the map, shape kept |
| AC4 — deactivate `PARKS_MAINT_TREES` → confirm text "Citizens stop seeing this category…" → gone from Sara's `GET /categories` within 60 s (timestamps) → reactivate (no confirm) | Moaz | ✅ Pass — **56.8 s** (limit 60 s) | Confirm text: "Citizens stop seeing this category in the app within a minute. Existing reports are not changed." PATCH `{is_active: false}` clicked 17:02:09.490Z (`200` at 17:02:09.556Z) → gone from Sara's list 17:03:06.288Z. This is the 60 s category cache (D5-2), so a result close to 60 s is expected. Reactivated 17:03:27.963Z: no confirm dialog, `200`; back in Sara's list 17:04:06.465Z (38.5 s) |
| AC5 — screenshots: departments, categories, zone editor, Arabic categories (`lang=ar`, `dir=rtl` via P6-02's switch, or `document.documentElement` set by hand if P6-02 is not merged) | Moaz | ✅ Pass | `assets/P6-03-departments.png`, `-categories.png`, `-zone-editor.png`, `-categories-ar.png`. P6-02 is not merged, so for the Arabic one `document.documentElement` was set by hand (`lang="ar"`, `dir="rtl"`) **and** the app's i18next instance was switched to `ar` from the page (the attributes alone do not translate the text). No horizontal overflow. Department names and "Fallen trees" stay in English because they are API data |

**Extra check on the real map** (mocked only in the Vitest suite, §6 #2):

| Check | Run by | Result | Evidence |
|---|---|---|---|
| Drag a vertex | Moaz | ✅ Works | The point followed the mouse and stayed where it was released. The map did not pan, the count stayed "Points: 5", and moving the mouse after release did nothing |
| Backspace undo | Moaz | ✅ Works | With focus on the map canvas after a click (open shape): "Points: 5" → "Points: 4"; the dialog stayed open |

AC3 c sample. This figure-8 touches itself at one point, so it passes the client "edges cross" check, but `ST_IsValid` rejects it:
```json
{"type":"Polygon","coordinates":[[[31.230,30.040],[31.250,30.040],[31.240,30.050],[31.250,30.060],[31.230,30.060],[31.240,30.050],[31.230,30.040]]]}
```

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | AC3 needs a pasted polygon that the **server** rejects, but a strict client check (touching + overlap) blocked every invalid shape before sending | The client check was stricter than "the edges cross" | The client flags **proper crossings** only (R4 "simple self-crossing check"). Self-touching and overlapping rings go to the server and come back as `INVALID_GEOMETRY` under the map. Tested both ways. |
| 2 | `CpMapContainer` passes no `onMouseDown`/`onMouseUp`, which vertex drag needs | Its passthrough list is fixed (P3-04) | Drag uses MapLibre listeners attached in `onLoad` (`map.on('mousedown', vertexLayer)`, `dragPan.disable/enable`). `CpMapContainer` is unchanged. |
| 3 | `jsx-a11y` refused `tabIndex`/`onKeyDown` on the editor group | A `role="group"` element is not interactive | Backspace is a native `keydown` listener on the group. It fires while focus is on an editor control or the map canvas, never in an input or textarea. |
| 4 | Generated `ZoneIn.boundary` is `{[key: string]: unknown}`, so an `interface PolygonGeometry` didn't fit it | An interface has no implicit index signature | `PolygonGeometry` is now a `type` alias |
| 5 | Page tests imported the feature's map stub, which `eslint-plugin-boundaries` refuses | pages → features only through `index.ts` | The page tests use small inline map stubs, like the existing page tests |
| 6 | Review before push: the list error states always offered "Try again" | `onRetry` was passed unconditionally | `canRetry(error)` (problem with `retryable: true`; network errors are retryable), tested with a 403 (no button) and a 503 (button) |
| 7 | Review before push: the zone dialog would have stayed 480 px | `cn` only joins classes, and `.max-w-dialog` comes after `.max-w-3xl` in the built CSS | `max-w-3xl!` (important modifier, not an arbitrary value). Checked in `dist/assets/index-*.css`: `.max-w-3xl\!{max-width:var(--container-3xl)!important}` |
| 8 | A vertex drag released outside the map canvas would never fire the map's `mouseup` (pan stays off, vertex keeps following) | Only `map.once('mouseup')` was used | Also a `window` `mouseup`; `onUp` runs once (tested) |
| 9 | Wrong line edited once while rewording `admin.common.errors.unavailable` (it hit `emergency.*.unavailable` first) | A broad regex | Restored straight away; the final diff of `en.json`/`ar.json` is only `-pages.admin` and `+admin` (checked with `git diff`) |

### 5b. R7 tests (Vitest)
- **`features/admin-config/model/model.test.ts` (33):**
  - validators: code regex accept/reject, name 1–80, SLA 1–720, sort 0–32767
  - polygon: rounding; `segmentsCross` (proper crossings only); square vs bow-tie; `checkPolygon` TOO_FEW / TOO_MANY (500 vs 499 vertices) / OUT_OF_RANGE / CROSSING / NO_AREA; figure-8 left to the server; `boundaryFromVertices` closed with the rounded first point; `ringToVertices`
  - paste: Polygon, Feature, bad JSON, Point, null geometry, holes, bad positions, empty
  - PATCH diff: department, category, zone (boundary only when the shape changed)
  - problems: 409 code, 422 geometry, 422 `errors[].field` plus the leftover notice, 404, 503/429, offline, other; `canRetry`
- **`DepartmentsTable.test.tsx` (10):** list; create (upper-casing, as-you-type check, POST body, toast, reload); 409 under the code field (cleared on edit); edit name only (code read-only, Save disabled until a change, PATCH `{name}`); deactivate confirm text + PATCH `{is_active:false}`, reactivate with no confirm; 503 "Wait 5 s"; offline keeps the values; 404 closes, toasts and reloads; a list 403 shows no "Try again", a list 503 does.
- **`CategoriesTable.test.tsx` (7):** `include_inactive=true` list with `categoryLabel`, inactive department label and "72 h"; create (select options incl. "(inactive)", no `sort_order` when empty, QA 5.5 toast, reload); client range checks send nothing; 409 under the code + 422 `department_id` under the select; edit PATCH with only the changed fields; deactivate confirm text; 503 on the confirm dialog "Wait 3 s".
- **`ZonesTable.test.tsx` (7):** overview source (active/inactive) + legend + "Show on map" (`fitBounds`, filled, row highlighted); 5 Tahrir points → POST ring rounded to 6 decimals and closed; bow-tie warning (+ "Close the shape before saving.") with no POST; pasted figure-8 → server `INVALID_GEOMETRY` message; paste of a Point → parse message; edit shows "Existing reports keep their zone." and sends `{name}`; 503 "Wait 4 s" keeps the shape.
- **`CpPolygonEditor.test.tsx` (12):** reducer add/move/undo(re-open)/close/clear/load; GeoJSON layers; `boundsOf`; click add + Undo + Close + Clear with a mocked map; a vertex click doesn't add, a first-vertex click closes; Backspace undo; drag via map listeners (pan off/on); a drag released outside the map ends on `window` `mouseup` (once); initial fit to an existing shape; paste error → load + `fitBounds`; crossing message styled `text-warning`; RTL render with help text.
- **Router/pages:** `router.test.tsx` "admin routes (P6-03)" (5): MANAGER `/admin` → `/admin/departments` with layout + sub-nav; DISPATCHER on `/admin` and `/admin/zones` → `/dispatcher` (the existing guard behaviour); signed-out on both → `/login`. `AdminLayout.test.tsx` (4): nav entries match the child routes, redirect + `aria-current`, keyboard Tab/Enter switching, RTL with no physical spacing classes. One page test each for Departments, Categories and Zones.

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The main console nav ("Admin" in `ConsoleLayout.tsx`) uses `end`, so it is not highlighted on `/admin/*` sub-pages | Cosmetic. The admin sub-nav still shows where you are. | **Handed to P6-02** (owner of `ConsoleLayout.tsx`): match `/admin` and every `/admin/*` path for that one link. I did not touch the file or add a test for it. |
| 2 | Vertex drag and the real map clicks are tested with a mocked map only (jsdom has no WebGL) | Resolved: drag, Backspace and map clicks work on the real map (§4b, 2026-12-12) | None |
| 3 | `CpPolygonEditor` (in `shared/`) reads its labels from `admin.zones.editor.*` | Fine while zones are its only user | If another screen reuses it, move those keys to a neutral `map.editor.*` namespace (wrap-up) |
| 4 | **Deliberate deviation from R5 "`403` → the existing role screen".** The role screen is the route guard (`RequireRole` → `RoleHome`, which sends a DISPATCHER to `/dispatcher`), and it works from the session role, which a `403` response cannot change. No console feature maps an API `403` to that screen (searched `src/`: none). So a `403` on a list shows `CpErrorState` with the server title and **no** "Try again" (not retryable), and a `403` on a write shows the server text in the dialog. Non-managers never reach these pages: the guard is tested on `/admin` and `/admin/zones`. | Only reachable if the server role differs from the session role (e.g. demoted while signed in) | If the architect wants a `403` to sign out or redirect, add it centrally in `shared/api/http.ts` (wrap-up decision) |

## 7. Manual human steps needed
- [x] Moaz: run the §4b rows on this branch, add the screenshots to `docs/m3/reports/assets/P6-03-*.png`, and paste the results into §4b (a follow-up commit or a PR comment that Youstina copies in) before the merge.

## 8. Contract & architecture checks
- [x] Endpoints, fields and error codes match SAD Table 4.4 / architecture §21.1 and the P6-01 as-built bodies (`DepartmentOut`, `CategoryOut` with `sort_order`/`is_active`, `ZoneOut`; `CODE_ALREADY_EXISTS`, `INVALID_GEOMETRY`, `VALIDATION_FAILED`, `NOT_FOUND`, `SERVICE_UNAVAILABLE`). No new endpoint.
- [x] eslint boundaries pass (pages → features through `index.ts`; the feature imports no other feature; `shared/` imports no feature)
- [x] No secrets or PII. The fixtures are demo data. No phone numbers anywhere.
- [x] OpenAPI: no route change in this task; generated web types regenerated with no diff
- [x] Design System tokens only (the guard test passes): no hex, no arbitrary values; logical properties (`ms-`, `start-`/`end-`, `border-s`); `max-w-3xl` (standard scale) for the wide dialog, `aspect-video` for the maps; layers resolve `--cp-primary` / `--cp-warning` / `--cp-text-muted` at runtime
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by `YoustinaM`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| DS §6 `CpPolygonEditor`: state that the client flags **proper edge crossings** only, and self-touching/overlap is left to the server (`INVALID_GEOMETRY`) | Matches "a simple self-crossing check" and keeps the AC3 server path testable | `DESIGN_SYSTEM.md` §6, architecture §21.3 (one sentence) |

## 10. Notes for the next task / reviewer (P6-06)
**Adding a sub-page** (e.g. crews):
1. `src/pages/admin/adminNav.ts` → append `{ path: 'crews', labelKey: 'admin.nav.crews' },` (and `staff`).
2. `src/pages/admin/adminRoutes.tsx` → import your page and append `{ path: 'crews', element: <CrewsPage /> },`.
3. Add `admin.nav.crews` (+ your `admin.crews.*` keys) to **both** `en.json` and `ar.json` (`i18n.test.ts` checks that the key sets match). The route is MANAGER-guarded already through the `/admin` parent. Nothing changes in `router.tsx` for an admin sub-page (only `/set-password`, which is public, needs its own line there).
4. A page is one line: `export function CrewsPage() { return <CrewsTable /> }`. Put the screen in your feature and export it from its `index.ts`.

**Query keys:**
- Departments: `queryKeys.civic.departments()` → `['civic','departments']`
- Every category (manager list): `[...queryKeys.civic.categories(), { include_inactive: true }]`. Invalidating `queryKeys.civic.categories()` (a prefix) refreshes this list and triage's active-only list.
- Zones: `queryKeys.civic.zones()`
- Crews: `queryKeys.civic.crews()` (the same key triage's assign dialog uses: invalidate it after a crew write so the assign dialog sees the change)
- Staff: `queryKeys.identity.staff(filters)`. **Never put a phone number in the filters** (§16).

A department write invalidates departments **and** categories. A category write invalidates the categories prefix. A zone write invalidates zones.

**Dialog / mutation pattern** (copy it, don't import it: features never import each other):
- `useXxxMutations()` returns `{create, update}` TanStack mutations whose `onSuccess` invalidates the keys above. The dialog calls `mutation.mutate(body, { onSuccess, onError: problem.onError })`. Submit is `<CpButton type="submit" form={formId} loading={isPending} disabled={waitSeconds > 0 || unchanged}>`, and its label switches to `Wait N s` during the §18 wait.
- `useConfigProblem(formFields, close, reload)` → `describeConfigProblem` maps:
  - `errors[].field` (when it is in `formFields`) → under that field (`problem.field('zone_id')`)
  - `CODE_ALREADY_EXISTS` → under `code`
  - `INVALID_GEOMETRY` → under `boundary`
  - `404` → close + reload + warning toast
  - `503`/`429` → countdown
  - status 0 → notice, values kept

  Call `problem.clearField(name)` in each field's `onChange`.
- PATCH: build the body from a pure "diff" function (`model/patch.ts`): only changed fields, never `null`, never `code`. `null` = nothing changed → Save disabled. P6-01 answers `422` for an empty PATCH or a `null`.
- Active switch: `ActiveSwitch` (`role="switch"`) + `useActiveToggle(update, reload)` + `ConfirmDeactivateDialog`. Deactivating asks and says what it hides; reactivating does not. For a crew the confirm text should say "No new work orders; its active work orders continue" (§21.1).
- Tests: `features/admin-config/test/{render.tsx, mapStub.tsx, fixtures.ts}` show the fetch-mock-by-URL helper, the clickable map stub and the exact P6-01 problem bodies. Copy what you need into your feature's `test/` folder (boundaries forbid importing across features).
