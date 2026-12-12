# P6-02 — Completion Report

| Field | Value |
|---|---|
| Task | P6-02 — Web console analytics page (`/analytics`): KPI row, open-defect heatmap, response-time bars, crew ratings — plus the console language switch (English / العربية) |
| Member | Zeyad Mohamed (`zeyadx911`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P6-02-web-analytics` @ `1c87a59` (code `e70f611`; this CI-results commit follows) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/65 (to `dev`, not merged) |
| Rebased on `origin/dev` at | `cad9d29` (P6-03 #64 merged; i18n conflict resolved by keeping both sides, see §5 #7) |
| Overall status | ✅ Complete — live-checked on my own laptop (16 GB); PR CI green |

## 1. Summary
- **`/analytics` (FR-14, DS §7 layout):** four `CpKpiTile`s (open defects = sum of `open_count` of the heatmap **view** call; median response time = `overall.p50_minutes`; average rating = `overall.avg_quality` with "Speed N ★" under it; open disputes from `GET /disputes?status=OPEN&limit=100`, `99+`), the open-defect heatmap (MapLibre `heatmap` + high-zoom `circle` layers, `--cp-heat-0..4` ramp, legend, category select from `GET /categories?include_inactive=true`, debounced `bbox`), response-time bars by crew or category (`CpBarChart`: p50 bar, p90 tick, "min", sorted by p50, 20 + "Show all"), and the sortable crew-ratings `CpDataTable`. Caption "Figures update every 5 minutes."
- **Filters in the URL (R1):** `?period=7|30|90` (default 30, window rounded down to the minute, `Z`), `?category=`, `?group=crew|category`, and the approved **`?map=now|period`** (default `now` = view, `source: "view"`; `period` = live, `source: "live"`). Every change replaces the history entry.
- **States (R6):** each panel loads on its own (skeletons), shows `CpErrorState` with "Try again" only when `retryable`, and applies the §18 wait rule on `503` (automatic retries wait `retryWaitSeconds`, then a disabled "Try again" with "Wait N s").
- **New design-system component `CpBarChart`** (HTML/CSS, logical properties only, RTL-safe; no chart dependency).
- **Language switch (R7):** EN / ع segmented control in the console header (`role="group"`, `aria-label` "Language", `aria-pressed`); `setLanguage` saves `cp.lang` (`try`/`catch`) and sets `lang` + `dir` on `<html>`; the saved language is applied at module start-up, so every route (login and `/admin/*` included) opens in it.
- **Extra item:** the Admin nav link is active on `/admin` and every `/admin/*` path (`end` dropped for that entry only; whole segments, so `/administrator` is not).
- Unused keys `pages.triage.empty*`, `pages.disputes.empty*`, `pages.analytics.empty*` removed (§20.10 #7).

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `frontend/web/src/features/analytics/api/analyticsApi.ts` | created | Generated-type aliases (`HeatmapOut`, `ResponseTimesOut`, `CrewRatingsOut`, `CategoryOut`, `CrewOut`, `DisputePage`, `GroupBy`) + the six calls |
| `frontend/web/src/features/analytics/api/queries.ts` | created | `useOpenDefectsKpi`, `useHeatmap`, `useResponseTimes`, `useCrewRatings`, `useOpenDisputeCount`, `useCrewNames`, `useCategories(includeInactive)`; `retryDelay` = §18 wait; keys from the existing `queryKeys.civic.*` |
| `frontend/web/src/features/analytics/model/filters.ts` | created | URL parse/write, `windowFor`, `toBbox` (clamp ±180/±90, 4 decimals) |
| `frontend/web/src/features/analytics/model/mappers.ts` | created | KPI values, `99+`, bar rows (crew name / category label by code, category colours), ratings sort, top cells |
| `frontend/web/src/features/analytics/model/heatLayers.ts` | created | Heatmap + circle layer specs (pure, ramp passed in) |
| `frontend/web/src/features/analytics/model/useAnalyticsFilters.ts` | created | URL-backed filters; the window ends at "now" (set at load, on every filter change, and every 5 min while the page stays open) |
| `frontend/web/src/features/analytics/ui/{KpiRow,HeatmapPanel,ResponseTimesPanel,CrewRatingsTable,PeriodChips,Panel,Segmented}.tsx` | created | The panels, panel frame + `QueryBody` (states, §18 wait), toggle-button group |
| `frontend/web/src/features/analytics/test/fixtures.ts` | created | Bodies from the P6-01 report §10, typed with the generated types |
| `frontend/web/src/features/analytics/model/{model,heatLayers}.test.ts`, `ui/panels.test.tsx` | created | Unit + panel tests |
| `frontend/web/src/features/analytics/index.ts` | edited | Public API |
| `frontend/web/src/shared/design-system/components/CpBarChart.tsx` (+ `.test.tsx`) | created | DS §6 `CpBarChart` |
| `frontend/web/src/shared/design-system/index.ts` | edited | One export line (approved) |
| `frontend/web/src/pages/AnalyticsPage.tsx` (+ `.test.tsx`) | edited / created | Page composition |
| `frontend/web/src/app/layouts/ConsoleLayout.tsx` (+ `.test.tsx`) | edited | Language switch; `end={to !== '/admin'}` |
| `frontend/web/src/shared/i18n/index.ts` (+ `i18n.test.ts`) | edited | `initialLanguage()`, `LANGUAGE_STORAGE_KEY`, `isLanguage`, start-up apply, `setLanguage` persists |
| `frontend/web/src/shared/i18n/{en,ar}.json` | edited | Appended `lang.*`, `analytics.*`; removed the three `empty*` pairs in place (no reorder/reformat) |
| `docs/m3/reports/P6-02_REPORT.md`, `docs/m3/reports/assets/P6-02-*.png` | created | This report + screenshots |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| none | `CpBarChart` + its export line are in task §3.1 and were approved before coding. `queryKeys.ts`, `src/pages/admin/**`, `src/features/admin-*/**`, `main.tsx`, `LoginPage.tsx` untouched. |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: lint 0 warnings, typecheck clean, 803 tests in 59 files passed (after the rebase on P6-03), build ✅. Types only from `src/shared/api/generated/openapi-civic.ts` (`npm run gen:api` left the generated files unchanged; no hand-written response type). |
| AC2 | ✅ | Live as Mona (§4b): four KPIs (`3114`, `1.0 min`, `4.0 ★` + "Speed 4.0 ★", `0`), heatmap over the demo tickets, bars for 3 crews, ratings table after the confirmed repairs — `P6-02-analytics-en.png`. Category grouping clicked in the browser → `response-times?group_by=category&from=2026-11-12T18:07:00Z&to=2026-12-12T18:07:00Z`, URL `?group=category`, rows "Street lighting 4.0 / Water & sewage 2.0 / Roads & pavement 0.0 min" (labels by code), bar colours `var(--cp-cat-lighting)`, `var(--cp-cat-water)`, `var(--cp-cat-roads)` — `P6-02-analytics-category.png` |
| AC3 | ✅ | §4b network list: 7 days → `from=2026-12-05T17:40:00Z&to=2026-12-12T17:40:00Z` on response-times + crew-ratings; "Reported in 7 days" → heatmap `from`/`to` + `bbox`, `source: live`; category → `category_id=2`; "Open now" → no window, `source: view`; zoom-in → smaller `bbox`. `history.length` stayed 3 (replace). `P6-02-analytics-filters.png` |
| AC4 | ✅ | Switch to ع → `<html dir="rtl" lang="ar">`, `cp.lang=ar`, reload keeps Arabic; Arabic headings on analytics, civic map, triage, disputes and `/admin` (dir `rtl`, Admin link `aria-current="page"`). `P6-02-analytics-ar.png`, `P6-02-triage-ar.png`, `P6-02-civic-ar.png`, `P6-02-disputes-ar.png`, `P6-02-admin-ar.png` |
| AC5 | ✅ | `docs/m3/reports/assets/P6-02-{analytics-en,analytics-ar,analytics-empty,analytics-error,analytics-filters,triage-ar,civic-ar,disputes-ar,admin-ar}.png` — demo/seed data only. The **empty** and **error** shots use responses mocked in the browser (Playwright `page.route`: empty rows / `503` + `Retry-After: 5` on response-times); everything else is live. |
| AC6 | ✅ | PR #65 after `1c87a59`: `web` ✅ (1m2s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (`Graphify` skipped: third-party app, plan limit — not a repo check) |

## 4. Verification commands — real results
```text
cd frontend/web
npm ci                      → added packages, found 0 vulnerabilities
npm run gen:api             → wrote openapi-civic.ts, openapi-emergency.ts, openapi-identity.ts (git diff: no change)
npm run lint                → eslint . --max-warnings 0  (no output = pass)
npm run typecheck           → tsc -b --noEmit (pass)
npm test -- --run           → Test Files 59 passed (59) · Tests 803 passed (803)   [before the rebase: 50 files / 683 tests]
npm run build               → ✓ built (main chunk ~2.0 MB, the known MapLibre warning, §18)

repo root
docker compose up -d --build   → exit 0; all 8 services healthy; migrate-*/seed jobs Exited (0)
make smoke (bash infra/scripts/smoke.sh; `make` is not installed on this Windows laptop)
  gateway /healthz 200 · identity/civic/emergency openapi 200 · jwks 200
  web console / 200 · /civic 200 · /api/nope 404 · CSP img-src allows http://localhost:9000 · smoke: done
cd frontend/web && npm run dev → http://localhost:5173, signed in as Mona (seed default password, not printed)
```
After the rebase on `origin/dev` the four web commands were run again: `npm ci` (510 packages, 0 vulnerabilities) · `gen:api` (generated files unchanged) · lint ✅ · typecheck ✅ · **59 files / 803 tests passed** · build ✅.

**PR CI:** PR #65 after `1c87a59`: `web` ✅ (1m2s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (`Graphify` skipped: third-party app, plan limit — not a repo check)

### 4b. Live verification (run by Zeyad on his own laptop, 16 GB — no proxy needed)
Data was created **through the gateway only** (no DB writes): Sara reported 5 tickets (photos via presigned `PUT`; 2 accepted, 3 merged into existing open tickets); one full repair on ticket `37008436…` (Mona triage MEDIUM + assign crew 1; Omar `START_TRAVEL`, `START_WORK`, completion photo 3 m from the pin; Sara confirms 5/4 → `CLOSED_VERIFIED`); two more repairs with a real gap between assignment and completion so the bars are not all 0 min (crew 2 ≈ 4 min, Sara 4/5; crew 3 ≈ 2 min, Sara 3/3). The local database also holds earlier load-test tickets, so "Open defects" is 3114.

| Step | Result | Evidence |
|---|---|---|
| `GET /analytics/heatmap?from=…` right after the reports | `200`, `source: live`, features present; the view (no `from`) still empty until the refresh | API output (ids shortened) |
| After the 17:33 Z view refresh: `GET /analytics/response-times?group_by=crew` | `{"rows":[{"group":1,"p50_minutes":0.0,…,"count":2},{"group":2,"p50_minutes":4.0,…,"count":1},{"group":3,"p50_minutes":2.0,…,"count":1}],"overall":{"p50_minutes":1.0,"p90_minutes":3.4,"count":4}}` | — |
| `GET /analytics/crew-ratings` | `{"rows":[{"crew_id":1,"avg_speed":5.0,"avg_quality":4.0,"count":1},{"crew_id":2,"avg_speed":4.0,"avg_quality":5.0,"count":1},{"crew_id":3,"avg_speed":3.0,"avg_quality":3.0,"count":1}],"overall":{"avg_speed":4.0,"avg_quality":4.0,"count":3}}` | — |
| `/analytics` as Mona (EN) | KPIs `3114` · `1.0 min` · `4.0 ★` (Speed 4.0 ★) · `0`; bars Zamalek Lighting 4.0 / Garden City Water 2.0 / Downtown Roads 0.0 min; ratings table 3 rows (default quality ↓); browser console 0 errors | `P6-02-analytics-en.png` |
| AC3 requests (decoded) | `response-times?group_by=crew&from=2026-11-12T17:40:00Z&to=2026-12-12T17:40:00Z` → 7 days `from=2026-12-05T17:40:00Z`; `heatmap` (KPI) and `heatmap?bbox=31.0834,29.9704,31.388,30.1184` (`source=view`, 308 cells); `heatmap?from=…&to=…&bbox=…` (`source=live`, 308); `heatmap?category_id=2&from=…&to=…&bbox=…` (`live`, 268); back to "Open now" → `heatmap?category_id=2&bbox=…` (`view`, 268); zoom in → `bbox=31.1596,30.0074,31.3118,30.0814`. URL `?period=7&map=period&category=2`; `history.length` 3 throughout | `P6-02-analytics-filters.png` |
| Response times by category | Click "Category" → `group_by=category` request, `?group=category`, category labels by code and `--cp-cat-*` colours | `P6-02-analytics-category.png` |
| Arabic | ع → `dir=rtl`, `lang=ar`, `cp.lang=ar`; after reload still Arabic; `/triage` h1 "الفرز", `/civic` "خريطة البلاغات", `/disputes` "الاعتراضات", `/admin` "الإدارة" — all `dir=rtl`; Admin link active on `/admin`; bars grow from the start (right) edge | `P6-02-analytics-ar.png`, `P6-02-triage-ar.png`, `P6-02-civic-ar.png`, `P6-02-disputes-ar.png`, `P6-02-admin-ar.png` |
| Empty period (mocked in the browser) | "No resolved repairs in this period", "No ratings in this period", "No open defects here · …", KPIs "—" | `P6-02-analytics-empty.png` |
| `503` (mocked, `Retry-After: 5`) | 1 + 3 automatic retries 5 s apart, then the problem title/detail, "Wait 5 s, then try again." with a disabled Try again; enabled after the countdown; Try again after unmocking → bars back | `P6-02-analytics-error.png` |
| `/admin/departments`, `/admin/zones` (P6-03, after the rebase) | Arabic: `dir=rtl`, Admin link `aria-current="page"` on both; sub-nav and table mirrored. Also unit-tested in `ConsoleLayout.test.tsx` (`/admin/zones`, `/admin/departments` active; `/administrator` not) | `P6-02-admin-ar.png` |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Live: MapLibre rejected the circle layer (`circle-radius … strictly ascending order`), 16 console errors | With `maxCount ≤ 1` the stops were `1 → 1` | `cellTop = max(2, top)` for the circle stops; `heatLayers.test.ts` checks every `interpolate` is strictly ascending for max 0, 1, 2, 24 (failed first, then passed). |
| 2 | Live: map 0 px high, legend swatches and the bar label column invisible / truncated | The theme resets Tailwind spacing to the token steps (0–20), so `h-96`, `w-32`, `w-48` generate nothing (unit tests cannot see CSS) | Map `aspect-video w-full`, swatches `h-2 w-6`, bar label `w-2/5`, value `w-20`. |
| 3 | Live: with slow/unreachable basemap tiles the heatmap panel stayed on its skeleton | The heatmap query waited for the map's first bounds (`onLoad`) | First call goes without `bbox` (same key as the KPI view call → one request); the map's bounds refine it later. Test "does not wait for the map". |
| 4 | Page right after a repair showed 2 of 3 crews, and an open page never showed newer figures | The window was anchored once at load (`to` rounded down to the minute) and nothing moved it; the windowless view calls never refetched (global `refetchOnWindowFocus: false`), so the caption "Figures update every 5 minutes" was not true on screen | `useAnalyticsFilters` moves `now` every 5 min (`ANALYTICS_REFRESH_MS`, the view refresh period, §20.5); the KPI view call and the "open now" heatmap get `refetchInterval` 5 min. Test "the window moves while the page stays open" (failed first, then passed). |
| 5 | `Date.now()` in render would break `react-hooks` purity | — | Window anchored in a `useState` initializer and moved in the filter setter (event handler). |
| 6 | `docker compose up --build` recreated the containers in the middle of the data setup | Build ran in the background | Waited for exit 0, re-ran smoke, continued. Volumes kept all data. |
| 7 | Rebase conflict in `en.json`/`ar.json` and `design-system/index.ts` with P6-03 | Both appended at the end; P6-03 removed `pages.admin` next to my edited lines | Kept P6-03's `admin.*` block and its `pages.admin` removal, then my `lang.*`/`analytics.*`; both export lines kept. Text edit only (no reformat); JSON parsed; parity test green. |
| 8 | `npm ci` after the rebase failed with `EPERM` on `lightningcss…node` | The Vite dev server (Windows) held the native module | Stopped the dev server, re-ran. |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **RTL/i18n in other features (not edited):** the civic-map table shows category names from the API ("Roads & Pavement") instead of the label by `code` (triage already uses the code label); zone, crew and department names are API names in English on every page, including the P6-03 admin tables (accepted limit, §18) | Mixed English names in the Arabic console screenshots | civic-map: use `categoryLabel` (P3-04 owner / M4). Zone/crew names: M4 (needs translated names in the API). |
| 2 | OpenFreeMap tiles were intermittently not delivered during the check (style + TileJSON + fonts loaded, no vector tiles; same on `/civic`) | Some screenshots show the heatmap over a blank basemap | External; the heatmap no longer depends on it (§5 #3). |
| 3 | Seconds-long demo repairs give `p50 = 0.0 min` | A crew can show an empty bar | Real data; the demo script should leave minutes between assign and complete. |
| 4 | The KPI disputes count and the nav badge both call `GET /disputes?status=OPEN&limit=100` (different query keys, different features) | One extra request on `/analytics` | Share a key via `queryKeys` in a later task (`queryKeys.ts` was out of my scope). |
| 5 | Dev only: React StrictMode double-mount shows one `ERR_ABORTED` per first request in the network list | None in production | — |
| 6 | Main JS chunk ~2.0 MB (MapLibre) | Known (§18) | M4 code-split. |

## 7. Manual human steps needed
None.

## 8. Contract & architecture checks
- [x] Endpoints / fields / codes exactly as architecture §21.2 / SAD Table 4.4 (the three `/analytics/*`, `GET /categories?include_inactive=true`, `GET /crews`, `GET /disputes`); no new endpoint, field or code.
- [x] eslint boundaries pass (features import only `entities` and `shared`; tests use the documented test-fixture exception).
- [x] No secrets or PII: no token, phone number, password or presigned URL in code, tests, logs, screenshots or this report; the live-check helper redacted them.
- [x] OpenAPI unchanged (web consumer only); generated types used, not hand-edited.
- [x] Design System tokens only (`guard.test.ts` green: no hex, no arbitrary values); heat ramp from `--cp-heat-0..4`, category colours from `--cp-cat-*`; never red.
- [x] No AI attribution in any commit or the PR text.
- [x] Commits authored by `zeyadx911`.

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record the URL param **`?map=now\|period`** (default `now`) for the heatmap mode: `now` → no `from`/`to` (`mv_defect_heatmap`, `source: "view"`); `period` → the page period's `from`/`to` (live, `source: "live"`) | Task R1/R3 needed a third state not named in §21.3; approved before coding | architecture.md §21.3 |
| Record that the heatmap panel's first request has no `bbox` (shared with the KPI view call) and the map bounds refine it | The panel must not depend on the external tile server | architecture.md §21.3 (as-built) |
| Note in DESIGN_SYSTEM §5/§9 that only the token spacing steps exist as Tailwind sizes (`h-96`, `w-32`, `w-48` silently produce nothing); `CivicMapPage` uses `h-96` below `xl` | Two layout bugs here came from this; the guard does not catch unknown utilities | DESIGN_SYSTEM.md §5/§9 |

## 10. Notes for the next task / reviewer
- **New i18n keys:** `lang.{label,en,ar}`; `analytics.caption`; `analytics.period.{label,days}`; `analytics.kpi.{openDefects,medianResponse,avgRating,openDisputes,speed,unitMin,unitStars,srOpenDefects,srMedian,srRating,srOpenDisputes,srNoData}`; `analytics.heatmap.{title,modeLabel,now,period,category,allCategories,fewer,more,legendLabel,truncated,empty,emptyHelp,srTop,srCell,tooltip}`; `analytics.bars.{title,groupLabel,crew,category,p50,p90,unit,empty,emptyHelp,showAll,showFewer,row}`; `analytics.ratings.{title,crew,speed,quality,count,empty,emptyHelp}`; `analytics.crewFallback`; `analytics.errors.{wait,network,generic}`. **Removed:** `pages.triage.{emptyTitle,emptyHelp}`, `pages.disputes.{emptyTitle,emptyHelp}`, `pages.analytics.{emptyTitle,emptyHelp}`.
- Search before deleting (after the change): `grep -rnE "pages\.(triage|disputes|analytics)\.empty" frontend/web/src` → **no matches**.
- `setLanguage(lang)` (from `@/shared/i18n`) is the only way to switch; it persists `cp.lang` and flips `dir`. New screens: logical CSS properties, `CpBarChart` for bars.
- Admin nav: P6-03/P6-06 sub-pages need nothing extra — `/admin/*` keeps "Admin" active.
- Heatmap query keys: `queryKeys.civic.analytics('heatmap', {from, to, category_id, bbox})`; the KPI uses the all-empty key.
