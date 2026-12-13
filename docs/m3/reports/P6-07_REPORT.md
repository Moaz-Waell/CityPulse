# P6-07 — Completion Report

| Field | Value |
|---|---|
| Task | P6-07 — An SOS sent while the dispatch subscriber reconnects never reaches an open console |
| Member | Moaz Wael |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `fix/P6-07-console-redis-gap` @ `1d7d3a3` (last code/evidence commit; only report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/68 |
| Rebased on `origin/dev` at | `09a2748` (already the tip of `dev`) |
| Overall status | ✅ Complete; known limitations in §6 |

## 1. Summary (3–6 bullets)
- **Root cause:** when the subscriber lost Redis, nothing told the open consoles. Their sockets stayed open, so they never re-read `GET /active`, and any `alert.new` published in that gap was lost to them.
- **Fix:** the hub now knows whether this process is subscribed to `emergency:dispatch`. On a loss it closes every console once with `1013` ("dispatch feed lost"), and it refuses new consoles with `1013` until Redis has confirmed the new `SUBSCRIBE`.
- **Web:** the console already reconnected and re-read `GET /active`. Its back-off restarted on every refused open, so it never grew; it now starts over only after a socket stayed open for 5 s.
- **Live:** 5/5 SOS shown without a reload after `docker compose restart redis`, and 5/5 when the SOS was sent inside the gap itself.
- **F3:** its console client now behaves like the web console. Against the old backend code it reports the bug (3 of 3 SOS unseen); against the fix, 0 unseen.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/emergency/src/emergency/adapters/realtime/pubsub.py` | edited | `on_up` after Redis confirms the `SUBSCRIBE` (before: after sending it); `on_down` on every failure, a listener crash included; redis-py retries set to 0 explicitly |
| `backend/packages/emergency/src/emergency/api/ws_hub.py` | edited | `feed_is_up`, `feed_up()`, `feed_lost()`, `close_consoles(code, reason)`; close markers can carry a reason |
| `backend/packages/emergency/src/emergency/api/console_ws.py` | edited | `1013` after the auth and role checks while the feed is down; no `await` between that check and the registration |
| `backend/packages/emergency/tests/ws/test_ws_redis_gap.py` | edited | `xfail` marker removed, nothing else |
| `backend/packages/emergency/tests/ws/test_ws_feed_state.py` | created | 7 tests (R5) |
| `docs/m3/reports/P6-07_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
All source and test edits below were approved by Moaz before they were made.

| Path | Why it was necessary |
|---|---|
| `backend/packages/emergency/src/emergency/main.py` | Adapters may not import `api`, so the composition root passes the two callbacks (one line) |
| `backend/packages/emergency/tests/ws/conftest.py` | `subscribed()` also waits for the hub. Redis counts the subscriber slightly before the listener has read the reply; a console opened in between would now be refused |
| `tests/resilience/checks.py` | F3 only: the console client reconnects with back-off, reads `GET /active` after each open and de-duplicates by alert id. An SOS is unseen only if it is in neither source. No limit was changed |
| `frontend/web/src/shared/realtime/consoleSocket.ts` + `.test.ts` | Back-off starts over only after 5 s open; 2 tests |
| `frontend/web/src/pages/DispatcherConsolePage.test.tsx` | 1 test for R4: refused twice, then the missed SOS is shown once |
| `docs/m3/qa/e2e/*`, `docs/m3/qa/resilience/*` | Written by `make e2e` and `make resilience` |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 static, unit, integration and web green, 0 xfailed | ✅ | §4: 2167 passed, 1 skipped, 0 xfailed; 75 passed; web 924 passed |
| AC2 `test_ws_redis_gap.py` 20/20 | ✅ | 20/20, twice (before and after the live checks). All of `tests/ws`: 10/10 |
| AC3 live: shown without a reload, 5 times | ✅ | 5/5 after a Redis restart, plus 5/5 inside the gap: §4b |
| AC4 `make e2e` 4/4; `make resilience` F3 | ✅ | 4/4. F3: accepted but not shown live = **0**; `alert.new` **5.0 s** after Redis is back |
| AC5 PR CI green, report written | ✅ | §4 |

## 4. Verification commands — real results
Run on the final code, after `git rebase origin/dev` (already up to date).
```text
$ uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
370 files already formatted
Success: no issues found in 339 source files
Contracts: 9 kept, 0 broken.

$ uv run pytest packages -q
2167 passed, 1 skipped in 274.43s (0:04:34)

$ uv run pytest tests/integration -q
75 passed in 65.78s (0:01:05)

$ for i in $(seq 1 20); do uv run pytest packages/emergency/tests/ws/test_ws_redis_gap.py -q || echo FAIL $i; done
gap 20/20
$ the same loop, 10 times, over packages/emergency/tests/ws
ws folder 10/10

$ npm run lint · npm run typecheck · npm test -- --run · npm run build      (frontend/web)
lint 0 · typecheck 0 · Test Files 68 passed (68), Tests 924 passed (924) · build 0

$ printf 'reset\n' | make reset     exit 0
$ make smoke                        exit 0 (see §5 #4)
$ make e2e                          exit 0
PASSED  E1 repair loop: intake_202_ms=10.0, receipt_accepted_s=0.27, distance_at_80_m=80.0, crew_1_ratings=0 -> 1, total_s=1.8
PASSED  E2 dispute: receipt_accepted_s=0.26, photos_loaded=3/3 (200), total_s=1.2
PASSED  E3 SOS: sos_201_ms=22.3, alert_new_ms=22.6, tracker_close=4000, archive_after_close_s=0.33
PASSED  E4 live config: category_visible_s=56.3, receipt=ACCEPTED, receipt_accepted_s=0.26
4 passed in 62.14s (0:01:02)

$ printf 'reset\n' | make resilience    exit 0, "resilience: all passed"
F1 PASS · F2 PASS · F3 PASS · F4 PASS   (runs 20261213T0311…–0317…Z)
```

**F3 (`docs/m3/qa/resilience/f3-20261213T031242Z.json`)**

| Measure | Bound | Measured |
|---|---|---|
| First `503` after Redis stops | ≤ 4 s (agreed, architecture §18) | **160.8 ms** ✅ |
| Every later `503` | ≤ 1 s | **≤ 61.8 ms** (25 of 25) ✅ |
| SOS accepted but not shown live | 0 | **0** |
| Console `alert.new` after Redis is back | 30 s | **5.0 s**, 51.4 ms after that SOS was sent; 9 SOS answered `503` before it |
| Console socket | — | closed `1013` twice (loss, one refusal), then stayed connected |

The script still applies its own 1 s bound to every `503`. This run met that too, so the script's exit code is 0. P6-05 measured 2.15 s for the first `503`: a later run can exceed 1 s and exit non-zero while still meeting the agreed bound.

**PR CI:** (PR #68, on `993a55a`) `backend` ✅ (5m20s) · `web` ✅ (1m13s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. The third-party "Graphify" check was skipped. The commit after it changes only this report.
```text
backend job: All checks passed! · 2167 passed, 5 skipped, 75 deselected in 175.96s (0:02:55) · 75 passed in 49.60s
```

### 4b. Live verification (Moaz's laptop, real browser)
Console open as Dina in Chromium, one page for all ten rounds. A page observer recorded when each alert row first appeared; the browser recorded **0 page loads** during the rounds. SOS sent as Ali, repeated until `201`, then cancelled.

| Round | `docker compose restart redis`: `201` after | Row shown after `201` | Subscriber cut only (`CLIENT KILL TYPE pubsub`): `201` after | Row shown after `201` |
|---|---|---|---|---|
| 1 | 4.93 s (33 × `503` first) | 10 ms | 0.01 s | 427 ms |
| 2 | 4.98 s (33) | 7 ms | 0.05 s | 396 ms |
| 3 | 5.62 s (34) | 510 ms | 0.05 s | 401 ms |
| 4 | 4.53 s (30) | 4 ms | 0.05 s | 230 ms |
| 5 | 5.61 s (34) | 3 ms | 0.05 s | 381 ms |
| | **5/5** | | **5/5** | |

The second variant is not in the task. After a full restart the `503` memo (R6) usually outlasts the gap; cutting only the subscriber puts the SOS inside it. The emergency log shows one `consoles closed` line per loss, also where the subscriber needed two attempts.

**Does F3 detect the bug?** The new F3 client was run three times with the subscriber cut:
```text
fixed code   shown after 462.8 / 425.8 / 496.2 ms (source: GET /active)
old backend  not shown within 10 s, 3 of 3; socket never closed
```

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | "Subscribed" was reported too early | `pubsub.subscribe()` only sends the command; the reply comes as a later message, which `ignore_subscribe_messages=True` hid | The listener reads the confirmation and only then reports `up` |
| 2 | redis-py can reconnect and subscribe again inside `get_message()`, which would hide a gap | `PubSub` retries according to the connection's retry policy. Version 8.2.0 retries 0 times here (measured) | Set to 0 explicitly, with a test, so an upgrade cannot change it unnoticed |
| 3 | The first full resilience run reported an SOS shown 3.8 s **before** it was sent | Bug in the new F3 client: it took the time before the blocking `recv()` | Fixed. That run's files were deleted and all of `make resilience` was repeated; only the second run is committed |
| 4 | The first `make smoke` printed `503` for the JWKS route but exited 0 | Identity was still starting right after the reset. Smoke treats that as a warning unless `SMOKE_STRICT=1` | Repeated: `200` |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Small window left between `GET /active` and the socket registration.** The console sends its auth frame and calls `GET /active` at the same moment. An SOS stored after that read but published before the server registers the socket is missed | A few milliseconds per (re)connect; not seen in any run | A `ready` frame: §9 |
| 2 | **The citizen app can miss a frame in the same gap.** Track sockets stay open (out of scope), and the app is not told. An `ACKNOWLEDGED`, `DISPATCHED` or `ON_SCENE` status stays missing until the next status frame or a reconnect (`ready {status}`). A final status corrects itself with the next GPS point. A lost `call.incoming` ends as `FAILED` (`CITIZEN_OFFLINE`) after 5 s | The citizen may see an old status; the dispatcher can call again | Close track sockets with `1013` too; the app already reconnects and buffers GPS |
| 3 | A connection that dies without a reset is noticed only after up to about 30 s (health check, as before) | Consoles stay open during that time. A Redis restart is noticed at once | Accept, or shorten `HEALTH_CHECK_S` |
| 4 | After a long outage the console may wait up to 30 s (the existing cap) before it reconnects | The price of not using up the gateway's WebSocket limit (60/min per IP) | None |
| 5 | Losing the feed also cuts call signalling for a moment | Audio already connected is peer-to-peer; a call still being set up can fail | None |
| 6 | The docstring of `test_ws_redis_gap.py` still says "Known bug" | Wording only; the task allowed removing the marker only | Reword in a later PR |

## 7. Manual human steps needed
- [ ] Shahd: review and merge.
- [ ] Architect: decide §9 and add the as-built notes to architecture §19.
- [ ] `docs/m3/tasks/P6-07.md` is not committed (protected path); it lands with the Phase 6 wrap-up.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4 (no route, frame or code added; `1013` was already in use)
- [x] `uv run lint-imports` (9 kept) and eslint boundaries pass
- [x] No secrets or PII in code, logs, fixtures or evidence (evidence scanned for tokens, phone numbers and presigned URLs: none)
- [x] OpenAPI export: not needed, no route changed
- [x] Design System: no UI change
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by the member's own git identity

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| **As-built feed rule:** a console is connected only while the process is subscribed to `emergency:dispatch`. Loss → `1013` "dispatch feed lost" to every console; auth while down → `1013` | This task (R1–R3) | architecture §19.7, §19.8, §19.12 (close codes) |
| **Console `ready` frame:** the server sends `{"type":"ready"}` after it registered the socket, and the console calls `GET /active` only then. It would also let the console tell a refusal from a real open | Closes §6 #1 | SAD Table 4.7, architecture §19.8, §19.11 |
| **Record the SOS `503` memo (R6):** `REDIS_DOWN_MEMO_S = 5.0` (`RealtimeRedis.mark_down`). Any Redis error makes every realtime call answer `503` for 5 s without touching Redis, so an SOS fails fast and the app shows direct dial. It counts from the last **failed call**, so SOS can answer `503` for up to about 5 s after Redis is back (measured 4.5–5.6 s after the restart command returned). The value is not longer than 5 s, so it was not changed | P6-05 §6 #4 | architecture §19.4, §19.10 |
| Decide whether track sockets follow the same rule | §6 #2 | architecture §19.8, §19.12 |

## 10. Notes for the next task / reviewer
- **Console back-off as built:** 0.5 s, 1 s, 2 s, 4 s … 30 s, each with jitter (50–100 %). The approved wording was "1 s, 2 s, 4 s …"; the first step stays at the existing 0.5 s because existing tests pin it.
- **Tests first:** the gap test and the new behaviour tests failed before the fix. Two were green from the start because they guard existing behaviour: the redis-py retry count and the page-level R4 test.
- A refused console can already show the missed SOS: it reads `GET /active` on every open, even one the server then refuses.
