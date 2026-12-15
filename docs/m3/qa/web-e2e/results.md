# Web end-to-end results: the console in a real browser (P7-04)

**Result: PASS.** Eight Playwright specs (16 tests) drive the real console through the gateway. The final suite passed **three times in a row** with retries 0 (runs 20–22). A new SOS was visible on the open dispatcher console **25 ms** (median) after its `201`, at most **27 ms**, in these runs (target < 1 s). The slowest of all 22 runs was 143 ms.

All 22 full runs are listed in section 4. Two failed, at the same step; the cause is a bug of the civic map page, described there. Runs 4 to 22 are nineteen green runs in a row.

## 1. Run header

| | |
|---|---|
| Date and time (UTC) | 2026-12-14 22:28 to 2026-12-15 00:05 |
| Commit | `e831c3e` (branch rebased on `dev` `6ee723a`) for the three official runs; the commit of every other run is in section 4 |
| Laptop | Backup demo laptop: 12th Gen Intel Core i7-1265U, 32 GB RAM, Windows 11 Pro |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB |
| Stack | `docker compose up` defaults (local providers), gateway image built from this branch |
| Data | One `printf 'reset\n' \| make reset` before run 2. Run 1 was on a database with the leftovers of earlier tasks. No reset after that, so every later run also works beside the data of the runs before it |
| Command | `make e2e-web`: refuses a stack that is not local (P7-08 guard), runs `make smoke`, then the suite |
| Tools | Playwright 1.66.0 (Chromium only), Node 26.13.1; graph: `uv run --with matplotlib python docs/m3/qa/web-e2e/plot_web_e2e.py` |

## 2. The scenario (QA 5.1, SAD Table 3.7, seen from the console)

| Part | In this test |
|---|---|
| Source | Ali, a citizen without a verified ID |
| Stimulus | One panic SOS: `POST /api/emergency/sos`, `UNCLASSIFIED`, through the gateway |
| Artifact | Emergency service, Redis, the `/ws/emergency/console` feed and the React console |
| Environment | Normal operation, nothing else running on the laptop |
| Response | The alert row and the map marker appear on Dina's open console |
| Response measure | Alert visible in less than 1 s |

## 3. Method

| Spec | What it proves | FR / QA |
|---|---|---|
| `auth` (4 tests) | Dispatcher → dark live console, manager → civic map, worker → "use the mobile app"; wrong password → neutral error; a phone typed in **Arabic-Indic digits signs in**; after logout the console is closed | Access control |
| `dispatch` (1) | SOS row and marker appear; acknowledge with a branch, dispatch, on scene, close; the alert leaves the live list; the archive has the whole timeline; the call button is ready | FR-06, FR-08, FR-13 (button only), QA 5.1 |
| `civic` (2) | A report shows as map pin and table row with its category label and photo; triage; assignment to the suggested crew. The map has a real height at 1024, 1280 and 1600 px | FR-03, FR-09 |
| `disputes` (1) | A disputed repair with its three photos, the open-disputes badge, the decision, the ticket closed by the manager | FR-12 |
| `analytics` (1) | Four figures with units, heatmap, response-time bars, crew ratings; the filters live in the URL | FR-14 |
| `admin` (4) | Department and category added, duplicate code refused, category deactivated; the four zones; crew with a worker added and removed; staff list with no phone number in any URL | FR-09, FR-14 |
| `password` (1) | `/set-password` answers the same for a number with and without an account | Privacy |
| `i18n` (2) | Arabic: right to left and no untranslated key on four pages | Usability |

- **Local stack only.** The suite's setup runs the P7-08 guard itself, so `npm run test:e2e` also refuses the demo stack. Checked: with the worker stopped it stops before the first login with "refused: the stack is up but its worker is not running".
- **Data.** Each spec makes what it needs through the public API, named `E2E_<run id>`. Reports go to a random Downtown point with no other ticket within 40 m (the API is asked for the box around each candidate point). Departments, categories and crews are deactivated at the end, because there is no delete.
- **No retries, no fixed waits.** A test waits for something visible, never for a number of seconds.
- **Sessions.** Refresh tokens can be used once, so the API client and the browser each have their own login. After every test, failed or not, the rotated browser token is saved for the next one. All sessions are revoked and deleted at the end of a run.
- **Logins.** 11 per run: 5 for the API users, 2 for the browser, 4 in `auth`. At most 4 within 10 s and 9 within 60 s (gateway limit: 10 per minute, burst 5). No `429` in any run.
- **SOS timing.** `Date.now()` in Node when the `201` arrives, and `Date.now()` inside the page in the first frame that shows the row. Both read the same clock. The row never appeared before the `201`, so no value was cut to 0.
- **One filtered answer.** Every run leaves one inactive test crew, and the assign dialog cannot scroll (P7-04 §6). Before opening that dialog, the `civic` spec removes inactive crews named `E2E crew …` from the crew list the page receives (from run 14 on). Everything else the console shows is the unchanged answer of the services.
- **Map.** The style and the tiles come from OpenFreeMap. No test checks a tile; a failed request to that service is counted in the run's JSON. There was none in the 22 runs.

## 4. Results

| Measure | Target | Measured | Pass |
|---|---|---|---|
| Official runs in a row, retries 0 | 3 | 3 (16 of 16 tests each) | yes |
| SOS `201` → row visible, official runs | < 1 s | median 25 ms, max 27 ms | yes |
| SOS sent → row visible, official runs | < 1 s | median 38 ms, max 56 ms | yes |
| SOS `201` → row visible, all 22 runs | < 1 s | median 26.5 ms, max 143 ms | yes |
| SOS sent → row visible, all 22 runs | < 1 s | median 48.5 ms, max 251 ms | yes |

**Every full run.** Raw data: `web-e2e-<run>.json`; one line per run in [`runs.csv`](runs.csv). The duration is the tests only, without the 20 s or so of paced logins at the start.

| # | Run (UTC) | Commit | Tests passed | Duration | `201` → row | Sent → row | Note |
|---|---|---|---|---|---|---|---|
| 1 | 20261214T222832Z | `6886ae1` + uncommitted suite | 16 / 16 | 69.2 s | 39 ms | 56 ms | Database not reset |
| 2 | 20261214T223704Z | `68904fc` | **15 / 16** | 300.7 s | 37 ms | 57 ms | First run after the reset: about 4 min of it is the wait for the worker's 5-minute view refresh. `civic` failed |
| 3 | 20261214T224240Z | `68904fc` | **15 / 16** | 83.4 s | 18 ms | 37 ms | `civic` failed |
| 4 | 20261214T224441Z | `68904fc` | 16 / 16 | 68.7 s | 36 ms | 64 ms | |
| 5 | 20261214T231033Z | `6c15a1f` | 16 / 16 | 65.6 s | 23 ms | 53 ms | `civic` closes the drawer after the map view is written |
| 6 | 20261214T231215Z | `6c15a1f` | 16 / 16 | 65.5 s | 30 ms | 45 ms | |
| 7 | 20261214T231357Z | `6c15a1f` | 16 / 16 | 67.7 s | 24 ms | 43 ms | |
| 8 | 20261214T231714Z | `19c1106` | 16 / 16 | 69.2 s | 32 ms | 44 ms | The dispatcher turns the sound on first |
| 9 | 20261214T231901Z | `19c1106` | 16 / 16 | 71.4 s | 26 ms | 69 ms | |
| 10 | 20261214T232049Z | `19c1106` | 16 / 16 | 66.8 s | 15 ms | 37 ms | |
| 11 | 20261214T233114Z | `d8f63e2` | 16 / 16 | 72.8 s | 143 ms | 251 ms | After the rebase, just after the rebuilt services started |
| 12 | 20261214T233308Z | `d8f63e2` | 16 / 16 | 76.9 s | 32 ms | 147 ms | |
| 13 | 20261214T233507Z | `d8f63e2` | 16 / 16 | 68.8 s | 33 ms | 51 ms | |
| 14 | 20261214T233828Z | `d716e68` | 16 / 16 | 68.5 s | 20 ms | 39 ms | Leftover test crews kept out of the assign dialog |
| 15 | 20261214T234016Z | `d716e68` | 16 / 16 | 66.8 s | 39 ms | 53 ms | |
| 16 | 20261214T234203Z | `d716e68` | 16 / 16 | 71.3 s | 19 ms | 54 ms | |
| 17 | 20261214T234528Z | `7d52774` | 16 / 16 | 70.2 s | 32 ms | 46 ms | Free points checked per point |
| 18 | 20261214T234719Z | `7d52774` | 16 / 16 | 69.9 s | 23 ms | 39 ms | |
| 19 | 20261214T234910Z | `7d52774` | 16 / 16 | 71.5 s | 17 ms | 32 ms | |
| **20** | 20261215T000004Z | `e831c3e` | 16 / 16 | 67.0 s | 27 ms | 56 ms | **Official 1** (setup refuses a non-local stack) |
| **21** | 20261215T000154Z | `e831c3e` | 16 / 16 | 70.5 s | 23 ms | 36 ms | **Official 2** |
| **22** | 20261215T000347Z | `e831c3e` | 16 / 16 | 74.8 s | 25 ms | 38 ms | **Official 3** |

Runs 1 to 10 were made before the branch was rebased, so their commits are not in the final history. The same changes are there as `1e400f0` (`6886ae1`), `f94a671` (`68904fc`), `4323e02` (`6c15a1f`) and `b2c9908` (`19c1106`). Each later change to the suite started a new set of three; the official set is the last one, on the final suite.

**Per spec, official runs** (all passed; seconds):

| Spec | Run 20 | Run 21 | Run 22 |
|---|---|---|---|
| `admin` | 8.7 | 8.0 | 7.9 |
| `analytics` | 2.6 | 2.8 | 3.4 |
| `auth` (includes waits for the login limit) | 18.3 | 18.7 | 18.5 |
| `civic` | 12.5 | 14.7 | 17.9 |
| `dispatch` | 14.5 | 14.9 | 15.9 |
| `disputes` | 1.9 | 2.2 | 2.3 |
| `i18n` | 4.1 | 4.8 | 4.7 |
| `password` | 1.6 | 1.4 | 1.3 |

**Why runs 2 and 3 failed.** On `/civic`, clicking a ticket opens its drawer and flies the map to it. When the drawer is closed within 300 ms after the map has stopped, it opens again: the delayed write of the map view puts the old `ticket=` back into the URL. The open drawer then covered the map and the pin could not be hovered. A probe that closed the drawer at 12 different moments brought it back in 12 of 24 tries, with the URL writes in exactly that order. The bug is older than this task and is reported in P7-04 §6; the spec now closes the drawer after the map view is in the URL.

## 5. Graph

| Graph | What it shows |
|---|---|
| [`web-e2e-sos-to-row.png`](graphs/web-e2e-sos-to-row.png) | Per run, the time from the `201` and from sending the SOS until the alert row is visible, with the 1 s target; the official runs are shaded |

## 6. Screenshots

1600 × 900, taken by the specs, from run 22. The people, phones and reports are seed and test data; the photos are a synthetic test picture.

| File | Caption |
|---|---|
| [`dispatcher-live-alert.png`](screenshots/dispatcher-live-alert.png) | A new SOS on the dispatcher console: alert row, map marker and notification |
| [`dispatcher-closed.png`](screenshots/dispatcher-closed.png) | The same alert after closing, in the SOS history, with its full timeline |
| [`civic-map.png`](screenshots/civic-map.png) | Civic map with grouped reports and the ticket table |
| [`triage-assign.png`](screenshots/triage-assign.png) | Assigning a triaged ticket: the crew of the right department and zone is suggested |
| [`dispute-review.png`](screenshots/dispute-review.png) | Dispute review: before, after and the citizen's photo |
| [`analytics.png`](screenshots/analytics.png) | Analytics: key figures, heatmap and response times. The scripted repairs take seconds, hence 0.0 min |
| [`admin-zones.png`](screenshots/admin-zones.png) | The four city zones |
| [`admin-crews.png`](screenshots/admin-crews.png) | Crew members; the inactive rows are crews of earlier test runs |
| [`console-arabic.png`](screenshots/console-arabic.png) | The analytics page in Arabic, right to left |

## 7. Interpretation

- **The browser adds little.** QA 5.1 measured 16.5 ms (p95) from the SOS to the console's WebSocket. Here, with the request itself and React's drawing included, sending to seeing took 32 to 69 ms in 20 of the 22 runs. The push path (Redis Pub/Sub and WebSocket, ADR-006) leaves most of the one-second target unused.
- **Two slower runs.** Runs 11 and 12 took 251 and 147 ms from sending to seeing. In both the `201` itself was slower (108 and 115 ms instead of about 20 ms). They were the first runs after the services were rebuilt and restarted, so a cold start is the likely reason; it was not examined further.
- **Limits.** One SOS per run, so 22 values, not a percentile under load: QA 5.1 is the load result. Browser, gateway and services share one laptop, so there is no real network. Chromium only. The voice call is checked by hand. The suite is run by a person and is not part of CI.

## 8. How to run

```bash
cd frontend/web && npm ci && npx playwright install chromium && cd ../..
docker compose up -d --build gateway     # after every web change
make e2e-web                             # all specs; writes the JSON and the screenshots
cd frontend/web && npm run test:e2e -- civic     # one spec; writes no JSON
uv run --with matplotlib python docs/m3/qa/web-e2e/plot_web_e2e.py   # runs.csv and the graph
```

The first run on an empty database waits up to 5 minutes for the analytics views. Both ways refuse to run on the demo stack.

## For the M3 PDF

| Scenario | Method | Stimulus | Measure | Target | Result | Pass |
|---|---|---|---|---|---|---|
| Console end to end | Playwright, Chromium, real gateway and services | 8 specs, 16 tests, 3 runs in a row, no retries | Tests passed | all | 48 of 48 | yes |
| QA 5.1 on the screen | Clock in the page, first frame with the row | One panic SOS per run | `201` → row visible | < 1 s | median 25 ms, max 27 ms (3 runs); max 143 ms over all 22 runs | yes |

Graph: `graphs/web-e2e-sos-to-row.png`. Suggested pictures: `dispatcher-live-alert.png`, `civic-map.png`, `dispute-review.png`, `analytics.png`, `console-arabic.png`.

## For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| SOS `201` → alert row visible, median / max, official runs (n = 3) | 25 / 27 | ms |
| SOS sent → alert row visible, median / max, official runs (n = 3) | 38 / 56 | ms |
| SOS `201` → alert row visible, median / max, all runs (n = 22) | 26.5 / 143 | ms |
| SOS sent → alert row visible, median / max, all runs (n = 22) | 48.5 / 251 | ms |
