# P7-04 — Completion Report

| Field | Value |
|---|---|
| Task | P7-04 — Playwright web E2E, console polish (digits, civic map) and the demo script |
| Member | Shahd Osama |
| Agent / model | — |
| Branch | `feat/P7-04-web-e2e` @ `60cbb87` before this CI-results commit (the official runs used `e831c3e`; only evidence and this report follow it) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/77 |
| Rebased on `origin/dev` at | `6ee723a` (P7-08, PR #76; contains P7-01, PR #75) |
| Overall status | ⚠️ Complete with open issues: three product bugs found by the suite (§6), not fixed here because they are outside the task's scope |

## 1. Summary
- **Arabic-Indic and Persian digits (R9).** One shared `toAsciiDigits` in `shared/lib/digits.ts`, now used by the login form (which sent digits as typed and got `401`), the staff dialog and `/set-password` (phone and code). In the live suite, a login typed in Arabic-Indic digits signs in.
- **Civic map (R10).** The map has a real height at every width: 60 % / 40 % of the height when stacked, 60 % / 40 % of the width from 1280 px. The table, sorting, pin tooltip and drawer show the same category labels as the triage page.
- **Playwright suite (R1–R6).** 8 specs, 16 tests through the real gateway. They run on a database that was **not** reset (run 1) as well as after a reset. **Runs 20–22 are three consecutive green runs with retries 0**, and runs 4–22 are nineteen green runs in a row. Every one of the 22 full runs is reported. Runs 2 and 3 failed because of a product bug, which the suite found.
- **QA 5.1 on screen:** a new SOS was visible on the console **25 ms** (median) after its `201`, max **27 ms**, in the official runs (target < 1 s). Over all 22 runs the median was 26.5 ms and the max 143 ms.
- **Demo script (R11):** `docs/m3/DEMO_SCRIPT.md`, 10 steps in 11:30, with presenters, devices, what to say (FR/QA/ADR), fallbacks into the runbook playbook, and real QA 5.1/5.2/5.3 numbers. QA 5.4 and 5.5 are placeholders until P7-03.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `frontend/web/src/shared/lib/digits.ts`, `digits.test.ts` | created | R9 helper + tests (both ranges, mixed input, other characters untouched) |
| `frontend/web/src/features/auth-login/ui/LoginForm.tsx` | edited | Converts the phone before sending |
| `frontend/web/src/features/auth-login/ui/LoginForm.test.tsx` | created | Arabic-Indic, Persian and mixed phones reach the API as ASCII; the password is never changed |
| `frontend/web/src/features/{admin-staff,set-password}/model/digits.ts`, `set-password/model/validators.ts`, `admin-staff/model/model.test.ts` | edited | The feature copies of `toAsciiDigits` are gone; they import the shared one. The duplicated test moved to `digits.test.ts` |
| `frontend/web/src/pages/CivicMapPage.tsx` | edited | `h-96` (no such size in the token scale) → `flex-3` / `flex-2` stacked, `xl:w-3/5` / `xl:w-2/5` side by side |
| `frontend/web/src/features/civic-map/model/useCivicMap.ts` | edited | `categoryName` = `categoryLabel` (i18n label by code, API name otherwise) |
| `frontend/web/src/pages/CivicMapPage.test.tsx` | edited | Label in table, pins, drawer and Arabic; layout classes; existing expectation now the label |
| `frontend/web/package.json`, `package-lock.json` | edited | `@playwright/test` 1.66.0 (exact, the version `npm view` gave on 15 Dec 2026), script `test:e2e` |
| `frontend/web/playwright.config.ts` | created | R1: Chromium, gateway URL, one worker, serial, retries 0, traces/screenshots on failure, 1600 × 900 |
| `frontend/web/e2e/*.spec.ts` (8) | created | R3 specs |
| `frontend/web/e2e/support/*` (8) | created | Env, API client (port of `backend/tests/e2e/client.py`), sessions, login pacing, fixtures, global setup (runs the P7-08 local-stack guard first) and teardown, evidence reporter |
| `frontend/web/tsconfig.json`, `tsconfig.e2e.json` (new), `eslint.config.js` | edited / created | `e2e/` is type-checked and linted; Node globals and no React-hook rule for Playwright fixtures |
| `.gitignore` | edited | `frontend/web/e2e/.auth/` (`test-results/` and `playwright-report/` were already ignored) |
| `Makefile` | edited | `e2e-web`: `require-local-stack` (from P7-08) → `smoke` → suite, with the seed password Compose uses |
| `docs/m3/qa/web-e2e/**` | created | `results.md`, 22 run JSON files, `runs.csv`, `graphs/web-e2e-sos-to-row.png` and the script that makes both (`plot_web_e2e.py`), 9 screenshots |
| `docs/m3/DEMO_SCRIPT.md` | created | R11 |
| `docs/m3/reports/P7-04_REPORT.md`, `assets/P7-04-civic-{1024,1280,1600}.png` | created | This report and the AC4 pictures |

`vite.config.ts` did not need a change: Vitest's `include` is `src/**/*.test.{ts,tsx}`, and `vitest list` collects 0 files from `e2e/` (§4).

### Out-of-scope edits
| Path | Why it was necessary |
|---|---|
| none | `tsconfig.e2e.json` and the report assets are new files of the listed kinds (`tsconfig*.json`, report) |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | After `npm ci` on the rebased branch: lint 0 problems, typecheck clean, Vitest **70 files / 936 tests passed** (incl. `digits.test.ts`, `LoginForm.test.tsx`, civic map tests), build ✓; **0 e2e files collected by Vitest** |
| AC2 | ✅ | Runs 20, 21, 22 (`e831c3e`): 16/16 each, retries 0. All 22 runs in `docs/m3/qa/web-e2e/results.md` §4 |
| AC3 | ✅ | 9 screenshots in `docs/m3/qa/web-e2e/screenshots/` (from run 22); `results.md` with the §22.2 layout, `runs.csv` and one graph made by a committed script |
| AC4 | ✅ | Arabic-digit login on the gateway build: `auth.spec` test 2 in every run (the request body is checked to carry ASCII digits; no picture, because the form would show the phone number). `/civic` at 1024/1280/1600 px: `civic.spec` test 2 in every run + pictures §4b |
| AC5 | ✅ | `docs/m3/DEMO_SCRIPT.md` links `DEMO_RUNBOOK.md` at the top and its playbook in every fallback; the runbook was not edited |
| AC6 | ✅ | `grep -rnE '\+20[0-9]{9,}\|eyJ[A-Za-z0-9_-]{10,}\|X-Amz-' docs/m3/qa/web-e2e docs/m3/DEMO_SCRIPT.md frontend/web/e2e` → empty (run before every evidence commit) |
| AC7 | ✅ | PR #77 at `60cbb87`: `web` ✅ · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4); report written |

## 4. Verification commands — real results

```text
$ cd frontend/web && npm ci && npm run lint && npm run typecheck && npm test -- --run && npm run build && npx playwright install chromium
found 0 vulnerabilities
> eslint . --max-warnings 0                       (exit 0)
> tsc -b --noEmit                                 (exit 0)
 Test Files  70 passed (70)
      Tests  936 passed (936)
✓ built in 2.83s
$ npx vitest list --filesOnly | grep -c e2e/
0

$ docker compose up -d --build && make smoke
smoke: done

$ for i in 1 2 3; do make e2e-web || echo "RUN $i FAILED"; done        # runs 20-22, commit e831c3e
  16 passed (1.6m)   evidence: docs/m3/qa/web-e2e/web-e2e-20261215T000004Z.json
  16 passed (1.7m)   evidence: docs/m3/qa/web-e2e/web-e2e-20261215T000154Z.json
  16 passed (1.8m)   evidence: docs/m3/qa/web-e2e/web-e2e-20261215T000347Z.json

$ docker compose stop worker && npx playwright test password && docker compose start worker   # guard check
Error: refused: the stack is up but its worker is not running; on a local stack run 'make up' first (see DEMO_RUNBOOK.md section 5)

$ uv run --with matplotlib python docs/m3/qa/web-e2e/plot_web_e2e.py
22 runs -> runs.csv, graphs/web-e2e-sos-to-row.png

$ grep -rnE '\+20[0-9]{9,}|eyJ[A-Za-z0-9_-]{10,}|X-Amz-' docs/m3/qa/web-e2e docs/m3/DEMO_SCRIPT.md frontend/web/e2e || echo CLEAN
CLEAN
```

**Logins per run** (from the run JSON): 11 in every run — 5 API users, 2 browser sessions, 4 in `auth.spec` (wrong password, Dina in Arabic-Indic digits, Mona, Omar). Peak: **4 within 10 s, 9 within 60 s** (limit 10 per minute, burst 5). No `429` in any run.

**Refresh tokens:** the browser token goes into `sessionStorage` with `page.addInitScript` (once per tab, guarded), not by a UI login per spec. Its file is deleted when it is handed out and rewritten with the rotated token in the fixture teardown, which also runs after a failed test. So a crashed worker leads to a fresh login, never to presenting a used token. API and browser have separate logins. The global teardown signs out every saved session and deletes the files.

**PR CI** (PR #77, commit `60cbb87`): `web` ✅ (1m40s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. `Graphify` (a third-party app) was skipped by its own billing limit; it is not one of the project's checks.

### 4b. Live verification (Shahd's laptop runs the stack; no proxy needed)
| Step | Run by | Result | Evidence |
|---|---|---|---|
| Login typed in Arabic-Indic digits on the gateway build | Shahd (suite) | ✅ lands on `/dispatcher`; request body ASCII | `auth.spec` test 2, runs 1–22 |
| `/civic` map at 1024 px (stacked) | Shahd (suite) | ✅ map 1024 × 439 px, table below | `assets/P7-04-civic-1024.png` |
| `/civic` map at 1280 px | Shahd (suite) | ✅ map 768 × 803 px, table beside it | `assets/P7-04-civic-1280.png` |
| `/civic` map at 1600 px, category labels | Shahd (suite) | ✅ map 960 × 803 px; "Roads & pavement", "Water & sewage" … | `assets/P7-04-civic-1600.png`, `qa/web-e2e/screenshots/civic-map.png` |
| WebRTC call from the console | — | not part of this task (§3.5); the button is checked enabled | DEMO_SCRIPT step 7 |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | First trial: `429` on a UI login | My pacing allowed 4 + 4 logins within 12 s; nginx forgives one login only every 6 s | Pacing: at most 4 within 10 s, 6 within 30 s, 9 within 60 s, kept in a ledger file shared by consecutive runs |
| 2 | "Closed" never showed in the drawer's timeline | Product: the drawer refetches before the archive has the last step, and the query stays fresh for 30 s (§6 #2) | The spec checks the full timeline on the freshly loaded SOS history page, after the archive has `CLOSED` |
| 3 | Analytics rating showed "—" right after the test rated a repair | The page's window ends at the last full minute (`windowFor`) | The precondition polls the API with the page's own window |
| 4 | Runs 2 and 3: `civic` failed at the pin hover | Product: closing the ticket drawer within 300 ms after the map stops reopens it (§6 #1). Proved with a probe: 12 of 24 closes at those moments reopened it | The spec closes the drawer only after the map view is in the URL. Not fixed in the product (out of scope) |
| 5 | The assign dialog grew past the screen after several runs | Each run leaves an inactive test crew, and `CpDialog` cannot scroll (§6 #3) | The `civic` spec leaves only inactive `E2E crew …` rows out of the crew list the page receives; disclosed in `results.md` |
| 6 | Free-point search compared only the newest 100 tickets | After a load test there are thousands | The API is asked for the 40 m box around each candidate point |
| 7 | The AC6 grep printed this run's local access and refresh tokens into the agent's session output once | Token files lived in `e2e/.auth/`, which AC6 greps | Never committed or published (gitignored). The approved `make reset` that followed revoked them; access tokens live 15 min. A global teardown now revokes and deletes every token file after each run, and the setup does the same for a run that crashed |
| 8 | `npm run test:e2e` had no guard against the demo stack (the P7-08 guard was only on the `make` targets) | On the demo laptop `localhost:8080` is the demo stack: the suite would send a real SOS, write test data and ask a real SMS code for a staff number | The global setup runs `infra/scripts/require-local-stack.sh` first and stops on any refusal; checked with the worker stopped |
| 9 | The screenshot helper's phone check could print the text it found on a failure | `toContainText` reports the whole page text | It counts matches inside the page and asserts on the count |
| 10 | Run 1 of the dispatcher picture showed "History" cut off | Before the first click the header shows "Click to enable sound" (§6 #4) | The spec turns the sound on first, as a dispatcher does |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Civic drawer reopens** (`useCivicFilters` / `TicketMap`): the view write is debounced 300 ms and calls `setSearchParams` with the parameters captured when the map stopped, so a `ticket=` removed in between comes back. The same lost update can undo a filter click made in that window | A manager who closes the drawer right after the fly-to sees it open again; demo risk is small, but it happens | Write the view with the latest URL (read `location.search` / a ref at write time, or `useSearchParams`' functional form on current params), plus a test that closes the drawer during the debounce |
| 2 | **Dispatcher drawer never shows the last timeline step**: it refetches on `alert.updated` before the archive wrote the step (~1 s), and the query is fresh for 30 s | After "Close alert" the open drawer's timeline ends at "On scene"; reopening within 30 s does not help | Refetch the detail again after the archive lag, as already done for calls (`CALL_ARCHIVE_LAG_MS`) |
| 3 | **`CpDialog` cannot scroll** (no max height, no overflow) | With about 14 or more crews (fewer on a smaller screen) a manager cannot reach "Assign" with the mouse; QA 5.5 adds crews | `max-h-screen` + scrollable body in `CpDialog` (design-system change) |
| 4 | Dispatcher rail header overflows while "Click to enable sound" is shown | "History" is cut off until the first click | Shorter label or an icon-only button in the rail |
| 5 | The `/civic` table waits for the map style to load before its first request (`onLoad` sends the bbox) | If OpenFreeMap is down, the table stays empty (finding only, as agreed) | Send the first list request without a bbox, as the heatmap does |
| 6 | `max-w-48` on the civic table's landmark cell produces nothing (not a token size), so long landmarks are not truncated | Wide table rows | Use a token size or a fraction |
| 7 | The civic map's category filter still lists API names; the table now uses labels | "Roads & Pavement" in the filter, "Roads & pavement" in the table | Use `categoryLabel` in `FilterBar` (not done: only the table was in R10) |
| 8 | The analytics picture shows "0.0 min" | Scripted repairs take seconds | Caption says so; the demo's step 8 uses data made beforehand |
| 9 | Test departments, categories and crews stay in the database (deactivated) | Lists grow by one row per run | None in M3 (no delete by design, §21.1); reset before a demo |

## 7. Manual human steps needed
- [ ] Before a demo rehearsal, fill the presenter names in `docs/m3/DEMO_SCRIPT.md`, and the QA 5.4/5.5 rows once P7-03 is merged.
- [ ] To run the suite elsewhere: `cd frontend/web && npm ci && npx playwright install chromium`, stack up, `make e2e-web`.

## 8. Contract & architecture checks
- [x] No endpoint, field, state or error code added; the suite uses the public API only
- [x] ESLint boundaries pass (`npm run lint`); `e2e/` imports only the generated API types from `src/`
- [x] No secrets or PII in code, evidence or commits (AC6 grep clean; phone numbers read from the seed manifest at run time; screenshots checked for phone numbers before they are taken)
- [x] OpenAPI unchanged; generated types not edited
- [x] Design System tokens only (`flex-3`, `flex-2`, fractions; no new size)
- [x] No AI attribution in any commit
- [x] Commits authored by `shahd-soud`

## 9. Proposed design changes (for the architect)
| Proposal | Reason | Affected docs |
|---|---|---|
| **Exception to CLAUDE.md §9 for the web E2E suite:** it loads the live OpenFreeMap style and tiles | The suite is manual and not in CI, and the PDF screenshots need real tiles. No spec asserts on tile content; the suite waits only for the style; a failed tile request is counted per run (0 in 22 runs). A run that fails because the service is down counts as failed, and the count of three starts again | CLAUDE.md §9, architecture §22.6 |
| Add `make e2e-web` and its session rules to CLAUDE.md §17 / architecture §22.6 (one login per role per run, `addInitScript` for the refresh token, tokens revoked at the end) | So P7-05 and later tasks reuse the pattern | CLAUDE.md §17, architecture §22.6 |
| Record §6 #1–#3 as M4 debt (or a Phase 7 polish item if time allows) | Found by this suite; #3 grows with every crew | architecture §21.6 / §22.9 |

## 10. Notes for the next task / reviewer
- `.auth/` holds tokens only while a run is going: the teardown deletes them. After an interrupted run, run the suite once (its setup revokes the leftovers) or delete `frontend/web/e2e/.auth/` before the AC6 grep, which also searches that ignored folder.
- One run takes about 1.7 min (plus up to 5 min the first time after a reset, waiting for the analytics views). Rebuild the gateway image after any web change: the suite tests what the gateway serves.
- `npm run test:e2e -- <spec>` runs one spec and writes no evidence JSON; only full runs do.
- Reviewer: the only response the suite changes is the crew list inside one civic test (§5 #5). Everything else is the services' real answer.
