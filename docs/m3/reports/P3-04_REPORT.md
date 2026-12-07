# P3-04 — Completion Report

| Field | Value |
|---|---|
| Task | P3-04 — Web civic console: MapLibre ticket map, ticket table, detail drawer with presigned photos, filters (+ storage origin in the console CSP) |
| Member | Moaz Wael (`Moaz-Waell`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P3-04-web-civic-map` @ `c99eb22` (last code commit; the report update is the commit after it) |
| PR | not opened yet (task says stop before the PR) |
| Rebased on `origin/dev` at | `eb8da45` (P3-02 merge, #35) |
| Overall status | ✅ Complete (PR CI pending — the PR is not opened) |

## 1. Summary
- `/civic` is now the civic console for **DISPATCHER and MANAGER**: filter bar on top, a clustered MapLibre ticket map (≈ 60 %) and a sortable ticket table (≈ 40 %) side by side from 1280 px (stacked below), and a detail drawer from the inline-end side.
- Filters live in the URL (`groups`, `category`, `zone`, `inView`, `ticket`, `lat`/`lng`/`z`), so a copied link reproduces the view. `GET /tickets` gets one `status=` per state of the selected groups, the viewport `bbox` (5 decimals, 300 ms debounced `moveend`; none at all when "Only tickets in the map view" is off), `limit=100`, follows `next_cursor` up to 5 pages and then says "Showing the newest 500 — zoom in"; refetch every 30 s while the tab is visible.
- `GET /zones` is called **only for MANAGER** (zone filter + dashed zone outline on the map); a DISPATCHER never calls it (unit test + live request log).
- Drawer: status badge, facts, coordinates with copy, presigned photos (lazy, `alt`, lightbox), status history; if a photo fails (expired / 403) the detail is refetched **once per ticket** and the images retry with the fresh URLs. An `actions` slot is left for P5-05. No phone number or reporter id is shown or requested.
- Gateway: the console CSP `img-src` gets the origin of `STORAGE_PUBLIC_ENDPOINT` at container start (`docker-entrypoint.d/40-storage-origin.sh`), so presigned photo URLs from MinIO load; a malformed value stops the gateway with a clear message; `/api/*` still sends no CSP; `make smoke` checks it.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `frontend/web/src/features/civic-map/index.ts` | edited | Public API of the feature (hooks, components, types, layer ids) |
| `frontend/web/src/features/civic-map/api/civicApi.ts` | created | Typed calls (`/categories`, `/zones`, `/tickets?…`, `/tickets/{id}`) on the generated `openapi-civic` types; the ticket list takes a ready `URLSearchParams` because `status` is repeated |
| `frontend/web/src/features/civic-map/api/queries.ts` | created | TanStack Query hooks: `useCategories` (stale 60 s), `useZones(enabled)` (MANAGER only), `useTickets` (5 pages, keepPreviousData, 30 s visible-only refetch), `useTicketDetail` (no refetch on focus) |
| `frontend/web/src/features/civic-map/model/filters.ts` (+ `filters.test.ts`) | created | URL ↔ filters/view, defaults, clear-all, `formatBbox`, `ticketQuery` (repeated `status=`, no `bbox` when off) |
| `frontend/web/src/features/civic-map/model/pagination.ts` | created | `fetchAllPages` (cursor follow, stop at 5 pages, `truncated`) |
| `frontend/web/src/features/civic-map/model/mapData.ts` | created | GeoJSON builders, layer ids, cluster settings, layer specs (pins by status group, selected pin 1.2× + 2 px `surface` outline, cluster bubbles + counts, zone outline) — pure, colours passed in |
| `frontend/web/src/features/civic-map/model/sortTickets.ts` | created | Client-side sort for every column (status in lifecycle order, severity LOW<MEDIUM<HIGH), relative time |
| `frontend/web/src/features/civic-map/model/useCivicFilters.ts` | created | URL-backed state (filters, view, `ticket=`), `replace` navigation |
| `frontend/web/src/features/civic-map/model/useCivicMap.ts` | created | Composes the queries, lookups (category/zone names), bbox, "select + fly past cluster zoom" |
| `frontend/web/src/features/civic-map/model/model.test.ts` | created | Pagination stop at 5 pages, GeoJSON, layer colour expressions, selected filter, zone outline, sorting, relative time |
| `frontend/web/src/features/civic-map/ui/FilterBar.tsx` | created | Status-group chips (aria-pressed, pin colour dot), category, zone (MANAGER only), "only in view", clear all |
| `frontend/web/src/features/civic-map/ui/TicketMap.tsx` | created | Clustered source + layers, cluster click → `getClusterExpansionZoom` + `easeTo`, pin click → select, hover popup (ref, category, status), debounced `moveend` |
| `frontend/web/src/features/civic-map/ui/TicketTable.tsx` | created | `CpDataTable` with the 8 R5 columns, sort, keyboard (Ref cell is a button), empty state |
| `frontend/web/src/features/civic-map/ui/TicketDrawer.tsx` | created | `CpDrawer` detail, photos (retry once per ticket), lightbox (`CpDialog`), history timeline, `actions` slot |
| `frontend/web/src/features/civic-map/test/fixtures.ts` | created | Test fixtures shaped like P3-01 report §10 |
| `frontend/web/src/pages/CivicMapPage.tsx` | edited | Composes filter bar + map + table + drawer; `CpErrorState` with the problem title, retry only if `retryable` |
| `frontend/web/src/pages/CivicMapPage.test.tsx` | created | Page behaviour tests (R8) with a MapLibre stub |
| `frontend/web/src/entities/ticket.ts` + `entities.test.ts` | edited | Pure helpers only: `TICKET_STATUS_GROUPS`, `statusGroupOf`, `statesForGroups`, `ticketRef` + tests |
| `frontend/web/src/shared/api/queryKeys.ts` | edited | `civic.categories()`, `civic.zones()` |
| `frontend/web/src/shared/i18n/{en,ar}.json` + `i18n.test.ts` | edited | `civic.*` keys appended (en + ar), key-presence test |
| `frontend/web/src/shared/api/generated/openapi-civic.ts` | unchanged | `npm run gen:api` → no diff (already current from P3-01 B) |
| `infra/nginx/snippets/csp.conf` | edited | `img-src … __STORAGE_ORIGIN__` |
| `infra/nginx/docker-entrypoint.d/40-storage-origin.sh` | created | POSIX `sh`: validates `STORAGE_PUBLIC_ENDPOINT`, strips the trailing `/`, renders `snippets/csp.conf` from the template with `sed` (`|` delimiter) |
| `infra/nginx/Dockerfile` | edited | Template `/etc/nginx/csp/csp.conf.tmpl` (from the render-csp stage), `COPY --chmod=755` the script to `/docker-entrypoint.d/`, render once with the default before `nginx -t` |
| `compose.yaml` | edited | gateway `environment: STORAGE_PUBLIC_ENDPOINT` only (`compose.demo.yaml` does not override the gateway, so it is unchanged; the demo value flows through `${STORAGE_PUBLIC_ENDPOINT}`) |
| `docs/m3/reports/P3-04_REPORT.md`, `docs/m3/reports/assets/P3-04-*.png` | created | This report + 4 screenshots |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `frontend/web/src/shared/design-system/components/CpMapContainer.tsx` (+ test) | Additive passthrough props (`initialViewState`, `interactiveLayerIds`, `cursor`, `onLoad`, `onMoveEnd`, `onClick`, `onMouseMove`, `onMouseLeave`, `mapRef`). R4 needs zoom 13 / URL view, clicks, hover and `flyTo`; the container hard-coded zoom 11 and exposed no events. Existing callers unchanged (new test "existing callers render exactly as before"). Approved by the member. |
| `frontend/web/src/shared/design-system/components/CpErrorState.tsx` (+ test, export in `index.ts`) | DS §6 component did not exist. Props `title`, `description?`, `onRetry?` (button only when given); tokens + Phosphor. Approved by the member. |
| `infra/scripts/smoke.sh` | R9 asks for a smoke check: `img-src` contains the storage origin and no `__STORAGE_ORIGIN__` placeholder is left. The expected origin is read from the **running gateway** (`docker compose exec -T gateway printenv STORAGE_PUBLIC_ENDPOINT`, default `http://localhost:9000`), so a LAN IP set in `.env` on the demo laptop does not make smoke fail. Approved by the member. |
| `frontend/web/src/shared/auth/roles.ts` + `frontend/web/src/app/router.test.tsx` | `PAGE_ROLES['/civic']` was `['MANAGER']` (P1-03), but R1/AC3 require DISPATCHER. Added DISPATCHER (task prompt wins, CLAUDE.md order); the router test that asserted a dispatcher does **not** see "Civic map" was changed to assert they do, and a "DISPATCHER may open /civic" test was added. The DISPATCHER landing page stays `/dispatcher`; `/civic` is light for both roles (route-based theme). Router test map stub gained `Source`/`Layer`/`Popup`. |
| `frontend/web/src/shared/design-system/components/{CpDrawer,CpDialog}.tsx` (+ `CpDrawer.test.tsx`) | Found in the live check: overlay + content had no z-index, so the table's sticky header (`z-10`) painted over the open drawer (screenshot before the fix showed Severity/Upvotes hidden). Added `z-40` (above sticky headers / map controls, below `CpToast` `z-50`). |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `npm run lint` 0 problems · `npm run typecheck` clean · `npm test -- --run` 27 files / 328 tests passed · `npm run build` ✓ · `npm run gen:api && git diff --exit-code src/shared/api/generated` → no diff (§4) |
| AC2 | ✅ | Tokens only (guard test passes: no hex, no arbitrary Tailwind values); Phosphor icons; badges = `CpStatusBadge` (labels per DS §3.1, existing `CpStatusBadge.test.tsx` covers all 12); pin colours from `CIVIC_PIN_TOKENS` resolved at runtime (`model.test.ts` "colours pins by status group"); light surface for both roles (live: `data-theme="light"`); Arabic RTL screenshot with the drawer open: `assets/P3-04-arabic-rtl-drawer.png` |
| AC3 | ✅ | Live, stack up with P3-01 + P3-02 on `dev`, 11 tickets + 1 merge created with curl (§4). Dina: pins + table, **0** `/api/civic/zones` requests in the Playwright request log; Mona: `/zones` called, zone filter + Downtown outline, URL `zone=1`, request `zone_id=1`; filters change URL + request; drawer photos `200` from `localhost:9000`, **no CSP console error**; 16-min expiry: old URL 403 → exactly one detail refetch → fresh URLs (`X-Amz-Date=20261207T140130Z`) load 200 (§4 "AC3 expiry"). Map interactions live: hover tooltip, pin click → drawer, cluster click → zoom in, lightbox, stacked layout < 1280 px (§4 "Map interactions"). Full-session Playwright records for Dina: 0 `/api/civic/zones`, 1 console error (the expected 401 before the token refresh) |
| AC4 | ✅ | `curl -sI localhost:8080/` → `img-src 'self' data: blob: https://tiles.openfreemap.org http://localhost:9000`; `/api/civic/categories` CSP count `0`; `STORAGE_PUBLIC_ENDPOINT=not-a-url` → gateway restarting with `40-storage-origin.sh: STORAGE_PUBLIC_ENDPOINT must be a plain http(s)://host[:port] origin …; got 'not-a-url'` (§4) |
| AC5 | ✅ | `docs/m3/reports/assets/P3-04-map-table-dispatcher.png`, `P3-04-drawer-photos.png`, `P3-04-manager-zone-filter.png`, `P3-04-arabic-rtl-drawer.png` |
| AC6 | ⚠️ | Report written. PR CI cannot run before the PR exists (the task says stop before opening it): paste `web`, `agent-docs`, `protected-docs`, `no-ai-attribution` from the PR here. Run locally on the branch: `web` commands green (§4); `protected-docs` logic → "No protected docs changed."; `.github/scripts/check-ai-attribution.sh` → "No AI attribution found in 5 commit(s) or the PR text." (`agent-docs` untouched: CLAUDE.md/AGENTS.md not edited.) |

## 4. Verification commands — real results
```text
$ cd frontend/web && npm ci
added 566 packages
$ npm run gen:api && git diff --exit-code src/shared/api/generated
gen:api: wrote src/shared/api/generated/openapi-{civic,emergency,identity}.ts   → no diff
$ npm run lint && npm run typecheck && npm test -- --run && npm run build
eslint . --max-warnings 0              → 0 problems
tsc -b --noEmit                         → ok
Test Files  27 passed (27) · Tests  328 passed (328)
vite build ✓ built (chunk-size warning for the 1.8 MB main chunk = MapLibre; it was already there before this task)

$ docker compose up -d --build && SMOKE_STRICT=1 make smoke     (full stack: AC3 also needs identity + worker + MinIO)
gateway: /docker-entrypoint.sh: Launching /docker-entrypoint.d/40-storage-origin.sh
         40-storage-origin.sh: console CSP img-src allows http://localhost:9000
GET /healthz -> 200 · identity/civic/emergency openapi -> 200 · jwks -> 200
GET / -> 200 · /assets/*.js -> 200 · /civic -> 200 · /api/nope -> 404 · /api/emergency/nope -> 404
CSP img-src allows http://localhost:9000
worker started (civic, identity, emergency) · smoke: done (no FAIL)

$ curl -sI localhost:8080/ | grep -i content-security-policy
Content-Security-Policy: default-src 'self'; script-src 'self' 'sha256-KdFNXLSNUq3YUasfQrLmbMDLDidl0R5Q2icW+2+paXc='; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://tiles.openfreemap.org http://localhost:9000; font-src 'self' data:; connect-src 'self' https://tiles.openfreemap.org ws://localhost:8080 wss://localhost:8080; worker-src 'self' blob:; child-src blob:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'
$ curl -sI localhost:8080/api/civic/categories | grep -ci content-security-policy
0
$ STORAGE_PUBLIC_ENDPOINT=not-a-url docker compose up -d gateway; docker compose logs --tail 5 gateway; docker compose up -d gateway
gateway: restarting (1)
/docker-entrypoint.sh: Launching /docker-entrypoint.d/40-storage-origin.sh
40-storage-origin.sh: STORAGE_PUBLIC_ENDPOINT must be a plain http(s)://host[:port] origin (no path, query or credentials); got 'not-a-url'
→ after the plain `up -d gateway`: running healthy, img-src … http://localhost:9000
```

**Script validation (local `sh`, scratch template):** accepted `""` (→ default), `http://localhost:9000`, `http://localhost:9000/` (→ no trailing slash), `https://abc.trycloudflare.com`, `http://192.168.1.20:9000`; rejected (exit 1) `not-a-url`, `http://h:9000/media`, `http://u:p@h:9000`, `http://h:9000?x=1`, `http://h :9000`, `ftp://h`, `http://h|evil`, and a value containing a newline.

**Seeding the tickets (AC3)** — as Sara (seed CITIZEN, VERIFIED, local seed password), 12 reports through the gateway: `POST /api/identity/auth/login` → per report `POST /api/civic/media/upload-urls {"media_type":"INITIAL","count":1}` → `PUT` a synthetic 1280×960 JPEG (generated, not an ID card) to the presigned URL with exactly the returned headers → `POST /api/civic/tickets` with `Idempotency-Key: <uuid4>` → `GET /api/civic/receipts/{id}`. Core of the script:
```bash
TOKEN=$(curl -sf -X POST localhost:8080/api/identity/auth/login -H 'Content-Type: application/json' \
  -d '{"phone_number":"+201000000009","password":"<seed password>"}' | jq -r .access_token)
up=$(curl -sf -X POST localhost:8080/api/civic/media/upload-urls -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"media_type":"INITIAL","count":1}')
curl -sf -X PUT "$(jq -r '.items[0].url' <<<"$up")" -H 'Content-Type: image/jpeg' --data-binary @defect_01.jpg
curl -s -X POST localhost:8080/api/civic/tickets -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -H "Idempotency-Key: $(uuidgen)" \
  -d "{\"category_id\":1,\"location\":{\"lat\":30.0444,\"lng\":31.2357},\"landmark_text\":\"Near the metro exit\",\"media_keys\":[\"$(jq -r '.items[0].key' <<<"$up")\"]}"
```
Result: reports 1–11 (11 points ≥ ~150 m apart, categories 1–5) → `ACCEPTED`; report 12 (8 m from report 1, same category) → `MERGED` (the merged ticket CP-625020CD then has 2 photos).

**AC3 live (Playwright, gateway build on :8080, 1440×900):**
```text
Dina (DISPATCHER): /dispatcher → nav "Civic map" → /civic?lat=30.04440&lng=31.23570&z=13.00, 11 rows, data-theme=light
  GET /api/civic/categories 200
  GET /api/civic/tickets?status=SUBMITTED&status=TRIAGED&status=ASSIGNED&status=EN_ROUTE&status=IN_PROGRESS&status=RESOLVED
      &status=DISPUTED_ESCALATED&status=REOPENED&bbox=31.19901%2C30.01456%2C31.27239%2C30.07423&limit=100 200
  /api/civic/zones requests: 0   (second fresh Dina session: 0 again; page has no horizontal scroll)
  console: 0 errors; 3 warnings, all from the OpenFreeMap liberty style itself
    ("layers[highway-shield-non-us].filter[1]: Expected value to be of type number…") — no CSP violation
Drawer (row "Near the metro exit" → ticket=625020cd-…, fly to zoom 16):
  GET /api/civic/tickets/625020cd-… 200
  GET http://localhost:9000/media/civic-media/uploads/7c1a…0009/104f07b2-….jpg?…X-Amz-Date=20261207T134451Z… 200
  GET http://localhost:9000/media/civic-media/uploads/7c1a…0009/69aa49ce-….jpg?…X-Amz-Date=20261207T134451Z… 200
  both <img> complete, naturalWidth 1280; console: 0 errors
Mona (MANAGER), separate browser context:
  GET /api/civic/categories, GET /api/civic/zones (options: All zones, Downtown, Zamalek, Garden City, Dokki)
  zone "Downtown" → URL …&zone=1 → GET /api/civic/tickets?…&zone_id=1&bbox=…&limit=100 → 7 rows, dashed zone outline drawn
  console errors: none
```

**Full-session Playwright records (Dina's page, MCP `browser_network_requests(all)` / `browser_console_messages(all)`):**
```text
filter "/api/civic/zones"                 → no requests   (same query with "/api/civic/(categories|tickets/)" lists 27 → the filter works)
console, level error, whole session        → 1: "Failed to load resource: … 401 (Unauthorized) @ …/api/civic/tickets?…" (expired access token, refreshed and retried)
console warnings                           → only the OpenFreeMap liberty style's highway-shield filter warnings; no CSP violation
```

**Map interactions (live, Dina, zoom 13, mouse on the map canvas):**
```text
hover a single pin            → tooltip "CP-76F8ADE1 · Street Lighting · Submitted"
click that pin                → URL …&ticket=76f8ade1-…, drawer "CP-76F8ADE1" opens
Esc                           → drawer closes, ticket= removed from the URL (other params kept)
click the "2" cluster         → z 13.00 → 14.00 (getClusterExpansionZoom + easeTo), cluster splits
drawer → "Open photo 1"       → lightbox "Photo 1 of 2", image naturalWidth 1280; Esc closes only the lightbox (drawer + ticket= stay)
layout 1440 px                → map 864 px | table 576 px side by side, no page horizontal scroll
layout 1200 px                → map and table stacked (both 1200 px wide)
theme toggle on /civic         → data-theme dark (--cp-primary #74a2db), back to light (#1d4f94)
```

**Final pass after `git fetch && git rebase origin/dev` (branch already up to date with `eb8da45`):** `npm ci` (566 packages) · `gen:api` no diff · lint 0 problems · typecheck ok · 27 files / 328 tests passed · build ✓ · `docker compose up -d --build gateway civic && SMOKE_STRICT=1 make smoke` → all lines OK, "CSP img-src allows http://localhost:9000", "smoke: done" · `/` img-src `… http://localhost:9000` · `/api/civic/categories` CSP count 0 · `not-a-url` → refused with the script's message, restored → running healthy.

**AC3 expiry (drawer left open 16 min):**
```text
Dina's page (the first browser context) kept the drawer of CP-625020CD open from 13:44:51Z (URLs signed X-Amz-Date=20261207T134451Z).
14:00:24Z  30 s ticket refetch → 401 (access token past 15 min) → POST /api/identity/auth/refresh 200 → retried automatically
           (the only console error of the whole session is this expected 401 "Failed to load resource"; no CSP violation at any time)
14:01:30Z  direct GET of the old photo URL → 403 (expired presigned URL)
           CDP Network.setCacheDisabled(true), then the visible <img> elements re-load their current (expired) src:
14:01:30.747Z  REQ GET localhost:9000/…/104f07b2-….jpg?…X-Amz-Date=20261207T134451Z…   (expired → img error)
14:01:30.747Z  REQ GET localhost:9000/…/69aa49ce-….jpg?…X-Amz-Date=20261207T134451Z…   (expired → img error)
14:01:30.758Z  REQ GET /api/civic/tickets/625020cd-…      ← exactly ONE detail refetch for both failures
14:01:30.782Z  RES 200 /api/civic/tickets/625020cd-…
14:01:30.788Z  REQ GET localhost:9000/…/104f07b2-….jpg?…X-Amz-Date=20261207T140130Z…   → RES 200
14:01:31.756Z  REQ GET localhost:9000/…/69aa49ce-….jpg?…X-Amz-Date=20261207T140130Z…   → RES 200
After: both <img> complete, naturalWidth 1280, X-Amz-Date=20261207T140130Z (fresh URLs); 0 "could not be loaded" tiles.
```
Note: Playwright's `response` listener recorded no line for the two expired image requests (it also skipped a few other responses in the session), so the 403 for them is shown by the direct GET of the same URL (403) and by the image `error` event that triggered the single refetch. Without disabling the cache an already-loaded image never re-requests its URL, so the cache was disabled to exercise the path a re-render or lightbox open would take; `refetchOnWindowFocus` is off for the detail query, so focus could not refresh the URLs instead.

**PR CI:** not run — the PR is not opened (task instruction). Run on the PR: `web`, `agent-docs`, `protected-docs`, `no-ai-attribution`.

### 4b. Live verification by proxy
Not needed — the stack and browser checks ran on Moaz's own laptop (task: "Live check by Moaz").

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | A DISPATCHER could not open `/civic` | `PAGE_ROLES['/civic']` was MANAGER-only since P1-03 | Added DISPATCHER (task R1/AC3), updated router tests (out-of-scope edit, §2) |
| 2 | `http()` cannot send `?status=A&status=B` | Its `query` type holds one scalar per key | `civicApi.getTicketPage` takes a `URLSearchParams` built by `ticketQuery`; the exact query string is unit-tested |
| 3 | Open drawer partly covered by the table header (live) | Sticky `thead` has `z-10`; `CpDrawer`/`CpDialog` had no z-index | `z-40` on overlay + content of both; test asserts it |
| 4 | Page scrolled sideways; Created/Landmark columns off-screen; `CP-` refs wrapped (live) | Table section without `min-w-0` grew to the table's width; hyphen line-break | `min-w-0` + `xl:w-3/5` / `xl:w-2/5`; `whitespace-nowrap` on Ref and Category |
| 5 | Coordinates shown as `31.23570 ,30.04440` in Arabic (live) | Bidi reordering of a number pair in RTL text | `dir="ltr"` on the coordinates span |
| 6 | `react-hooks/set-state-in-effect` lint error (resetting failed photos when new URLs arrive) | setState inside an effect | Failed photos are keyed by **URL**, so fresh presigned URLs automatically get a new try — no effect needed |
| 7 | Page test could not import the feature's fixtures (boundaries rule pages → features only via `index.ts`) | The rule has no carve-out for tests | One `/* eslint-disable boundaries/dependencies */ … enable` block around that single test-only import (commented); production code is unaffected |
| 8 | Seed images are only synthetic ID cards | — | Generated plain synthetic JPEGs in a scratch folder (not committed) for the defect photos |
| 9 | Smoke check would fail on the demo laptop | It read `STORAGE_PUBLIC_ENDPOINT` from the host shell, while compose reads `.env` | Read it from the running gateway container (review finding) |
| 10 | First smoke edit contained a raw CR byte inside `tr -d '…'` | Escaping slip while generating the edit | Rewritten as a literal `'\r'`; all changed files scanned: no CR bytes |
| 11 | `npm ci` EPERM on `lightningcss…node` during the final pass | The Vite dev server used for the Arabic screenshot kept running after its task was stopped | Stopped that `vite.js` process, reran `npm ci` and all checks |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The console has no language switcher; the Arabic screenshot was taken on the Vite dev server (proxying to the gateway) by calling the app's own `setLanguage('ar')` | None for P3-04 (keys exist in `ar`, RTL works) | A language toggle in `ConsoleLayout` (app shell task) |
| 2 | Category and zone names come from the API in English only | Arabic UI shows English category/zone names | Localised names are a data/contract change (architect) |
| 3 | The selected ticket is a single pin only above the cluster zoom (15); row click flies to zoom 16, a pin click below zoom 15 is not possible (it would be a cluster) | By design of clustering | none |
| 4 | Main JS chunk 1.8 MB (MapLibre) | Vite size warning (pre-existing) | Lazy-load the map pages later if needed |
| 5 | 3 MapLibre console warnings from the OpenFreeMap liberty style (highway shield filters) | Noise only | none (third-party style) |
| 6 | Esc pressed within ~50 ms of opening the photo lightbox closes the lightbox **and** the drawer (measured: 0 ms → both close; 50/150/400 ms → only the lightbox) | Not reachable by a person; Radix registers the new dismissable layer in an effect | none, or re-check after a Radix update |
| 7 | The image retry runs once per drawer open. A drawer left open past a second expiry (~30 min) shows the "could not be loaded" tile instead of refreshing again | Minor; closing and reopening the drawer loads fresh URLs | If needed, reset the guard when `expires_at` of the loaded detail has passed |

## 7. Manual human steps needed
- [ ] Open the PR (`feat/P3-04-web-civic-map` → `dev`) and paste the CI results into §3 AC6 / §4.
- [ ] Gateway image must be rebuilt (`docker compose up -d --build gateway`) to pick up the CSP change; a new `STORAGE_PUBLIC_ENDPOINT` (e.g. LAN IP for the demo) then needs only a gateway restart.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 + architecture §17 exactly (`status` repeatable, `bbox` order, `limit` ≤ 100, `next_cursor` opaque, detail `history`/`photos` fields; `ticket_ref` computed client-side as §17 says)
- [x] eslint boundaries pass (feature reached only via `index.ts`; one commented test-only exception, §5 #7)
- [x] No secrets or PII in code, logs, fixtures, or commits (no phone numbers/reporter ids displayed; the seed password is the documented local default and is not in the repo diff; synthetic photos only, not committed)
- [x] OpenAPI unchanged (no route changes); generated types current
- [x] Design System tokens only (guard test), Phosphor icons, status vocabulary
- [x] No AI attribution in any commit (`git log --format=%B origin/dev..HEAD` shows no trailers)
- [x] Commits authored by the member's own git identity (Moaz Wael)

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record `/civic` = DISPATCHER + MANAGER | P1-03 had MANAGER only; P3-04 R1 widens it | architecture.md (console pages/roles), P1-03 notes |
| Add z-index layering to DS §6 (sticky headers 10, drawer/dialog 40, toast 50) | Avoid overlay bugs like §5 #3 in later pages | DESIGN_SYSTEM.md §6 (and a token if wanted) |

## 10. Notes for the next task / reviewer (P5-05, P6-02)
**Public exports (`@/features/civic-map`):** `useCivicMap` (all page state: `filters`, `setFilters`, `clear`, `selectedId`, `select`, `selectAndFly`, `initialView`, `onViewChange`, `mapRef`, `categories`/`zones`/`tickets` queries, `ctx` {`categoryName`, `zoneLabel`}, `zoneBoundary`, `isManager`), `FilterBar`, `TicketMap`, `TicketTable`, `TicketDrawer`, `useTickets`, `useTicketDetail`, `useCategories`, `useZones`, types `Category`, `Zone`, `TicketListItem`, `TicketDetail`, and `CIVIC_LAYER`, `CIVIC_SOURCE_ID`.

**Drawer `actions` slot (P5-05):** `<TicketDrawer … actions={(ticket) => <TriageButtons ticket={ticket} />} />` renders in the drawer footer once the detail is loaded. Compose it in `CivicMapPage` (or the triage page); after a mutation invalidate `queryKeys.civic.ticket(id)` and `queryKeys.civic.all` (or `['civic','tickets']`).

**Query keys:** `queryKeys.civic.categories()` → `['civic','categories']`, `queryKeys.civic.zones()` → `['civic','zones']`, `queryKeys.civic.tickets({status, category_id, zone_id, bbox})` (status = comma-joined states, only for the cache key; the request repeats `status=`), `queryKeys.civic.ticket(id)`.

**Adding a map layer (P6-02 heatmap):** add a source id + layer spec next to `civicLayers()` in `model/mapData.ts` (pure, colours passed in — use `HEATMAP_RAMP_TOKENS` + `resolveTokenColor` from `shared/map/layers.ts`, never hex), render `<Source><Layer/></Source>` as a child of `TicketMap` (or a new component passed to `CpMapContainer`), and add the layer id to `interactiveLayerIds` only if it should receive clicks. `LAYER_IDS.heatmap` already exists.

**CSP placeholder mechanism:** `infra/nginx/snippets/csp.conf` has two placeholders. `__INLINE_SCRIPT_HASHES__` is filled at **build** time by `render-csp.mjs` (console stage); the result is stored as `/etc/nginx/csp/csp.conf.tmpl` (outside `snippets/`; all snippet includes are explicit paths, no glob). `__STORAGE_ORIGIN__` is filled at **every container start** by `/docker-entrypoint.d/40-storage-origin.sh` (run by the nginx image's entrypoint, as root, before nginx starts), which writes `/etc/nginx/snippets/csp.conf`. Another runtime origin = add a placeholder to `csp.conf` and a `sed` line (validated input, `|` delimiter) to that script (or a new `4x-*.sh`). The Dockerfile renders once with the default so `nginx -t` at build checks the final file.
