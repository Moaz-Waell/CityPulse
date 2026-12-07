# P4-03 — Completion Report

| Field | Value |
|---|---|
| Task | P4-03 — `worker.emergency` archive consumer (snapshot upsert + `seq`, history, calls, trail LineString) + 90-day phone purge; Call controller (FR-13 WebRTC signalling rules, call status, 30 s no-answer, `VOICE_PROVIDER=fake\|webrtc`) |
| Member | Shahd Osama (`shahd-soud`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P4-03-archive-call` @ `3150b23` (code + generated API) + this report commit |
| PR | #45 — https://github.com/Moaz-Waell/CityPulse/pull/45 |
| Rebased on `origin/dev` at | `b619116` (P4-02 #44; includes P4-01 A #40, P4-01 B #41). `dev` did not move during the task |
| Overall status | ✅ Complete (all ACs met, PR CI green) |

## 1. Summary
- **Archive consumer** `emergency.archive` / `archive-workers` (`worker.emergency.archive`):
  - `build_archive_consumer(*, concurrency=4, repository=None, trails=None)`, with `batch = concurrency`;
  - one transaction per event: parent upsert guarded by `last_event_seq`, then the child write (history, call, audit, track), then `COMMIT`;
  - `DEL emergency:trail:{id}` only after the `ALERT_CLOSED` commit; the runtime `XACK`s after that;
  - `PermanentError` on any malformed payload;
  - `scrub` removes `snapshot.reporter_phone` and fails closed (unparsable `data` is dropped from the dead letter);
  - `on_dead` logs ids only.
- **SQL** (`emergency.adapters.archive_repository`):
  - parent `INSERT … ON CONFLICT (id) DO UPDATE … WHERE emergencies.last_event_seq < EXCLUDED.last_event_seq`;
  - history `ON CONFLICT (source_event_id) DO NOTHING`;
  - calls: insert-only for `CALL_REQUESTED`, upsert guarded by the call's own `last_event_seq` for `CALL_STATUS`;
  - `audit_log` only if no row has that `source_event_id`;
  - track as `ST_GeogFromText('SRID=4326;LINESTRING(…)')` with `ON CONFLICT DO NOTHING`;
  - D4-7 purge `UPDATE`.
- **Purge timer** `emergency.purge_phone`: every `EMERGENCY_PURGE_INTERVAL_S` (default 3600 s) and once at start; logs the row count only.
- **Call controller** `POST /api/emergency/{id}/call` (DISPATCHER only, tag `Call`) returns `202 {call_id, status: "QUEUED", ice_servers}`, or `404 EMERGENCY_NOT_FOUND`, `409 ALERT_FINAL`, `409 CALL_IN_PROGRESS`. `WEBRTC_ICE_SERVERS` is validated once in `create_app`; a bad value stops the start.
- **`CallService`** (`emergency.domain.call_service`) implements `CallSignalling`. Every status change goes through `AlertStore.mutate` with the kernel's `call_state` functions.
  - Sender checks per CLAUDE.md §6.
  - Relays go through the dispatch bus. `hangup` and `reject` relays go in the same `mutate` as the status change.
  - A 1 s deadline tick runs as a background task.
  - `VOICE_PROVIDER=fake` uses a timeline driven by the same tick (`adapters/voice_fake.py`: RINGING +1 s, IN_PROGRESS +3 s, COMPLETED +8 s, nothing sent to the app).
- **Live:** one full alert, a fake call, a webrtc reject and an offline call, and a worker crash with redelivery were all archived correctly. Archive lag (`XADD` to commit) median 14.2 ms.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/emergency/src/emergency/adapters/archive_repository.py` | created | `ArchiveWrite` + row dataclasses, `SqlArchiveRepository.apply` (one transaction) and `purge_phones` |
| `backend/packages/emergency/src/emergency/domain/call_service.py` | created | `CallService` (`request`, `console_frame`, `citizen_frame`, `delivered`, `tick`), `VoiceMode`, `parse_ice_servers`, sender checks, relays, "connected" memory |
| `backend/packages/emergency/src/emergency/adapters/voice_fake.py` | created | `FakeVoice.step(alert, now)`: the §19.8 fake timeline from public kernel transitions |
| `backend/packages/emergency/src/emergency/api/call.py` | created | `POST /{id}/call`, `CallStartedOut`, `call_deadlines` background task (1 s, errors logged at most once a minute) |
| `backend/packages/emergency/src/emergency/main.py` | edited | my lines only: imports, `install_calls()`, `parse_ice_servers` in `create_app`, `install_calls(...)` in the lifespan, call router, `BACKGROUND_TASKS.append(call.call_deadlines)` |
| `backend/packages/worker/src/worker/emergency/__init__.py` | edited | `register()`: archive consumer (`EMERGENCY_ARCHIVE_CONCURRENCY`, int ≥ 1) + purge timer on the `emergency_archive` pool |
| `backend/packages/worker/src/worker/emergency/archive.py` | created | parse/plan, handler, `RedisTrail`, `scrub`, `log_dead`, factory |
| `backend/packages/worker/src/worker/emergency/purge.py` | created | `purge_interval`, `purge_once`, `build_purge_timer` |
| `backend/packages/worker/tests/emergency/test_archive_handler.py` | created | 47 unit tests: each event type, permanent failures, trail order/dup/none, delete-after-commit, scrub, dead-letter log, factory, settings, purge |
| `backend/packages/emergency/tests/test_call_service.py` | created | 50 unit tests: every R7 rule on a fake clock, 11 drop cases + finished/unknown/fake, relays, `WatchError` retry, concurrent `connected`, memory clearing, ICE validation, fake timeline, logs |
| `backend/packages/emergency/tests/api/test_call_api.py` | created | 6 API tests on real Redis: 202 body/hash/event, 409 `CALL_IN_PROGRESS`, 409 `ALERT_FINAL`, 404, **MANAGER/CITIZEN/WORKER → 403, none → 401**, OpenAPI tag |
| `backend/packages/emergency/tests/test_kernel_lifespan.py` | edited | `CallService` (not `NullCallSignalling`) after startup; call timer in `BACKGROUND_TASKS` exactly once; invalid `WEBRTC_ICE_SERVERS` stops the start |
| `backend/tests/integration/test_emergency_archive.py` | created | R9 (a) full alert through the API, (c) redelivery, (b) out of order, (e) purge, (f) dead letters scrubbed |
| `backend/tests/integration/test_emergency_call.py` | created | R9 (d) fake call → `emergency_calls` with `duration_sec`; webrtc reject + citizen offline (incl. published frames); `CALL_STATUS` before `CALL_REQUESTED` |
| `compose.yaml` | edited (1 line) | worker `EMERGENCY_ARCHIVE_CONCURRENCY: ${EMERGENCY_ARCHIVE_CONCURRENCY:-4}` |
| `docs/api/openapi-emergency.json`, `frontend/web/src/shared/api/generated/openapi-emergency.ts` | regenerated | `POST /{id}/call` (generated last, after the final rebase) |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/emergency/tests/test_kernel_lifespan.py` | Asserted `NullCallSignalling`; approved in the plan (deviation 1) |
| `backend/packages/worker/tests/test_registry.py` | `test_modules_register_nothing_yet[emergency]` became false; replaced by "registers the archive consumer + purge timer" and a bad-concurrency test |
| `backend/packages/worker/tests/test_worker_lifecycle.py` | Start log now says `consumers: 4`, `timers: ["dlq-trim", "emergency.purge_phone"]` |
| `backend/tests/support/emergency_harness.py` (new) | Shared helpers of the two integration files: pytest runs with `--import-mode=importlib`, so test modules cannot import each other; `tests/support` is on `pythonpath` (like `pg_harness`). Also holds `truncate_emergency`, because `test_migrations_all` expects an empty `emergencies` table in the shared session database |
| Test file names | `test_call_api.py` sits in `tests/api/` (to use the P4-01 B `api` fixture). The fake-voice tests live in `test_call_service.py` (same importlib reason) |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | ruff/format/mypy clean; `lint-imports` **9 kept, 0 broken**; 754 unit + 71 integration tests pass (§4) |
| AC2 | ✅ | Alert `fe82fd26…` (simulator as Ali + Dina's REST actions): row CLOSED with every timestamp, 5 history rows, 4 audit rows, track `point_count` 13 = `ST_NPoints` 13, `EXISTS emergency:trail:…` → 0 (§4 "AC2") |
| AC3 | ✅ | `202 {call_id, status: QUEUED, ice_servers:[stun…]}`; second `POST` → `409 CALL_IN_PROGRESS`; console `call.updated` QUEUED 25.783 → RINGING 27.105 → IN_PROGRESS 29.116 → COMPLETED 34.136; row COMPLETED, `duration_sec` 5, `twilio_call_sid` NULL; audit `EMERGENCY_CALL` |
| AC4 | ✅ | `VOICE_PROVIDER=webrtc` (see §5 #6): `call.incoming` delivered → RINGING → simulator `call.reject` → NO_ANSWER, log `reason: "DECLINED"`, console got the relayed `call.reject`. Simulator stopped → second call QUEUED 52.721 → FAILED 58.281 (5.6 s), console `call.hangup reason=CITIZEN_OFFLINE`; both rows archived |
| AC5 | ✅ | Worker stopped, 3 full alerts, worker started → all 3 rows CLOSED with 5 history / 4 audit / track, `XPENDING` 0, trails deleted. Crash: a forced kill between `COMMIT` and `XACK` (method in §5 #5) → 4 pending, redelivered after `min_idle`, `XPENDING` 0, duplicate queries on history **and** audit return 0 rows |
| AC6 | ✅ | `docker compose logs emergency worker \| grep -E "\+20[0-9]{9}\|a=candidate\|v=0\|eyJ" \| wc -l` → **0**; `grep -ciE 'reporter_phone\|"sdp"\|candidate:'` → 0 |
| AC7 | ✅ | PR #45 checks: `Graphify` pass 2m34s · `agent-docs` pass 5s · `backend` pass 3m58s · `no-ai-attribution` pass 6s · `protected-docs` pass 5s · `web` pass 56s |

## 4. Verification commands — real results
After the final rebase check and API regeneration (HEAD `3150b23`):
```text
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
  All checks passed! · 315 files already formatted · Success: no issues found in 296 source files
  Contracts: 9 kept, 0 broken.
uv run pytest packages/emergency/tests packages/worker/tests -q
  754 passed, 1 skipped in 58.01s   (skip: test_kyc_cv_regression, no cv2 outside the worker image; existed before)
uv run pytest tests/integration -q
  71 passed in 53.78s
cd .. && docker compose up -d --build emergency worker && SMOKE_STRICT=1 make smoke
  smoke: done   (worker started: consumers 4, timers ["dlq-trim","emergency.purge_phone"])
  Note: the very first run right after a rebuild printed "smoke: FAILED (SMOKE_STRICT=1)" while the
  new containers were still starting; the next three runs passed with every check 200.
docker compose exec -T postgres psql -U postgres -d citypulse_db -c "SELECT status, count(*) …"
   CLOSED | 10 · FALSE_ALARM | 2
   tracks: fe82fd26… 13 · 7c5ca713… 12 · eb07804d… 9 · c6496c64… 4 · 12b809dd… 4
   calls:  COMPLETED 5 · NO_ANSWER (null) · FAILED (null)
docker compose exec -T redis sh -c '… redis-cli XPENDING emergency.archive archive-workers'
  0
docker compose logs emergency worker | grep -E "\+20[0-9]{9}|a=candidate|v=0|eyJ" | wc -l
  0
cd frontend/web && npm run lint && npm run typecheck && npm test -- --run && npm run build
  eslint 0 warnings · tsc ok · Test Files 27 passed, Tests 328 passed · ✓ built in 2.21s
```
AC2 queries (alert `fe82fd26-3290-43e5-b6a7-f1922294fee4`), run with
`docker compose exec -T postgres psql -U postgres -d citypulse_db -c "…"`:
```sql
SELECT id, status, branch, last_event_seq, created_at, acknowledged_at, dispatched_at, on_scene_at,
       closed_at, reporter_phone IS NOT NULL AS phone_kept
  FROM emergency.emergencies WHERE id = 'fe82fd26-3290-43e5-b6a7-f1922294fee4';
SELECT from_status, to_status, changed_at FROM emergency.emergency_status_history
 WHERE emergency_id = 'fe82fd26-3290-43e5-b6a7-f1922294fee4' ORDER BY changed_at;
SELECT emergency_id, point_count, ST_NPoints(trail::geometry) AS npoints, started_at, ended_at
  FROM emergency.emergency_tracks WHERE emergency_id = 'fe82fd26-3290-43e5-b6a7-f1922294fee4';
SELECT action, target_type, details FROM emergency.audit_log
 WHERE target_id = 'fe82fd26-3290-43e5-b6a7-f1922294fee4' ORDER BY id;
```
```bash
docker compose exec -T redis sh -c "REDISCLI_AUTH=\$(cat /run/secrets/redis_password) redis-cli EXISTS emergency:trail:fe82fd26-3290-43e5-b6a7-f1922294fee4"
```
Results:
```text
emergencies: CLOSED | AMBULANCE | last_event_seq 6 | created 23:25:14.557 | ack 23:25:51.103 |
             dispatched 23:25:52.847 | on_scene 23:25:54.611 | closed 23:26:04.437 | phone_kept t
history:     NULL→RECEIVED · RECEIVED→ACKNOWLEDGED · ACKNOWLEDGED→DISPATCHED · DISPATCHED→ON_SCENE · ON_SCENE→CLOSED
tracks:      point_count 13 | ST_NPoints(trail::geometry) 13 | 23:25:14.557 → 23:25:47.679
audit_log:   EMERGENCY_ACKNOWLEDGE | EMERGENCY_DISPATCH | EMERGENCY_ON_SCENE | EMERGENCY_CLOSE
             details e.g. {"to_status":"ACKNOWLEDGED","from_status":"RECEIVED","source_event_id":"1796685951104-0"}
EXISTS emergency:trail:fe82fd26-… → 0
```
AC5 duplicate checks after the crash:
```text
SELECT source_event_id, count(*) FROM emergency.emergency_status_history GROUP BY 1 HAVING count(*) > 1;  → (0 rows)
SELECT details->>'source_event_id', count(*) FROM emergency.audit_log GROUP BY 1 HAVING count(*) > 1;    → (0 rows)
3 crash alerts: CLOSED | seq 6 | history 5 | audit 4 | point_count 4  (each)
redelivered entries 1796686310920-0, …18630-0 (committed before the kill), …18677-0, …18730-0 → handled again at 23:33:40
```
**PR CI** (`gh pr checks 45`, head `a12c22a`):
```text
Graphify	pass	2m34s	https://app.graphify.com/moaz-s-workspace-adca1b/reviews?run=d66d7ce8-5449-43e8-ad22-e6fcd238fabd	
agent-docs	pass	5s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47947589706/job/147076992730	
backend	pass	3m58s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47947589723/job/147076992606	
no-ai-attribution	pass	6s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47947589706/job/147076993094	
protected-docs	pass	5s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47947589706/job/147076993143	
web	pass	56s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47947589661/job/147076992464	
```

### 4b. Live verification by proxy
Not needed: Shahd's laptop ran the stack (AC2–AC6 above).

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `from test_call_service import …` failed | pytest runs with `--import-mode=importlib` | Fake-voice tests merged into `test_call_service.py`; integration helpers in `tests/support/emergency_harness.py` |
| 2 | `test_migrations_all::test_runtime_logins_find_their_tables[emergency]` failed only in the full run | My integration tests left rows in the shared session database | `archive` fixture truncates the 5 emergency tables before and after (civic pattern) |
| 3 | Pub/Sub capture in the webrtc test was empty | `get_message(ignore_subscribe_messages=True)` returns `None` for the subscribe ack too, ending the loop | Stop on 3 quiet reads instead of the first `None` |
| 4 | Live: the seed password returns `401 INVALID_CREDENTIALS` for Sara and Nour on this laptop (Ali, Dina, Karim and Mona log in fine); my driver later hit `429` on login | Cause not checked (`seed-identity` last ran 9 h before; Nour arrived with P3-06, so she may not be seeded in this database). The `429` was from the driver logging in once per action | Used Ali (and Dina) for every live check; the driver now does all four actions on one login. Re-running `seed-identity` may fix Sara/Nour |
| 5 | AC5: a timed `SIGKILL` landed after the burst (18 events drained in ~100 ms) | Archive handlers are fast | Deterministic crash: an admin `LOCK TABLE emergency_status_history` held 20 s, worker started (4 handlers blocked), `docker compose pause redis`, lock released (transactions commit, `XACK` cannot), `docker compose kill -s KILL worker`, unpause, start → redelivery after `min_idle` 60 s |
| 6 | Note 6 asked to switch `VOICE_PROVIDER` through `.env` | Reading `.env` is denied in this session, so I could not edit it safely | `VOICE_PROVIDER=webrtc docker compose up -d emergency` (a shell variable overrides `.env` in compose interpolation; `compose.yaml` unchanged), verified with `printenv` = `webrtc`, then `docker compose up -d emergency` back to `fake`. The variable switched is **`VOICE_PROVIDER`** |
| 7 | `main.py` briefly had CRLF endings | A Python `write_text` on Windows | Converted back to LF before committing |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | "Connected from both sides" lives in the emergency process's memory (`(alert_id, call_id) → sides`), as the task asked (no new hash field). Cleared at IN_PROGRESS, at a terminal status, and when the alert leaves `emergency:live` | With 2+ emergency replicas, the two `call.connected` frames could land in different processes; the call then reaches NO_ANSWER after 30 s instead of IN_PROGRESS. A restart between the two frames has the same effect | Accepted for M3 (one emergency container). M4: a hash field or a Redis set per call |
| 2 | **No `ringing_since`** (member note 2): kernel `expire` counts the RINGING deadline from `call_requested_at` | Ringing lasts 30 s minus the delivery time (delivery is normally milliseconds; at most 5 s) | None for M3 |
| 3 | Fake timeline runs on the 1 s tick | Each step can be up to 1 s late; `duration_sec` is 4–6 (live: 5) | None |
| 4 | Relays of `offer`/`answer`/`ice` check the alert with one `HGETALL`, then publish (not atomic with a status change) | A frame racing a hangup may still be relayed; clients ignore frames for a call they ended | None |
| 5 | The `audit_log` guard `details->>'source_event_id'` has no index | One sequential scan of `audit_log` per dispatcher/call event | M4: expression index (migration, Moaz) |
| 6 | A dead letter whose `data` is not a JSON object keeps no `data` at all (scrub fails closed) | That entry cannot be replayed (it could not be parsed anyway) | None |
| 7 | **R8 gap:** when an alert reaches a final state during a call, the kernel's `end_for_final` ends the call inside the lifecycle `mutate` (`emergency_state_machine.apply`), not through `CallService` | No `call status` log line for those `ALERT_FINAL` / `COMPLETED` endings (the `CALL_STATUS` event, `call.updated` and both `call.hangup`s are still sent and archived) | P4-01 B / kernel: log `call status` in the lifecycle path when its `Change` sets `call_status`, or let `CallService` observe it |
| 8 | Main-stream entries still hold `reporter_phone` in their snapshot until `MAXLEN` trimming (unchanged design, Table 4.8) | Redis-only, trimmed | Already listed as M4 technical debt in ADR-011 |

## 7. Manual human steps needed
- None. To try webrtc locally see §10 "Switching `VOICE_PROVIDER`".

## 8. Contract & architecture checks
- [x] Endpoint, fields and codes exactly §19.8 / Table 4.5: `POST /{id}/call` → `202 {call_id, status, ice_servers}`, `404 EMERGENCY_NOT_FOUND`, `409 ALERT_FINAL`, `409 CALL_IN_PROGRESS`; no new code. Archive `detail` shapes read exactly as §19.6
- [x] `uv run lint-imports` 9 kept (`worker.emergency` imports only `emergency.adapters.{archive_repository, realtime.keys, realtime.codec}`, `emergency.domain`, `citypulse_common`, `worker.runtime`)
- [x] No secrets or PII in code, logs, fixtures or commits. Test phone numbers are the documented seed/test numbers; AC6 grep 0
- [x] OpenAPI export + web types regenerated after the final rebase
- [x] Design System: no UI work
- [x] No AI attribution in any commit
- [x] Commits authored by `shahd-soud`
- [x] No schema change (`twilio_call_sid` stays NULL); the emergency service still never writes PostgreSQL

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| **For Moaz (kernel):** `call_state.request` should also emit `call.updated` (QUEUED) to every console | AC3 / §19.8 "every change → `call.updated`". `CallService` adds it today with `Change.then` | `emergency/domain/call_state.py`, architecture §19.8 |
| **For Moaz (kernel):** a terminal call status should reach the peer that did not end it | `rejected`, `hangup` and `expire` emit no peer frame. `CallService` adds: the peer's `call.hangup`/`call.reject` relayed in the same `mutate`, and for deadlines (`CITIZEN_OFFLINE`, `NO_ANSWER`) `call.hangup {reason}` to the app **and** to the call's dispatcher | `call_state.py`, architecture §19.8 (write down "`call.reject` relayed counts as the hangup for the console") |
| Expression index `audit_log ((details->>'source_event_id'))` in emergency (and civic) | §6 #5 | migration (M4) |
| Document in architecture §19.8 that the RINGING deadline counts from `call_requested_at` | §6 #2 | architecture §19.8 |

## 10. Notes for the next task / reviewer (P4-04, P4-05, P7-01)

### Call frame sequence (`VOICE_PROVIDER=webrtc`)
1. Console: `POST /api/emergency/{id}/call` →
   `202 {"call_id":"9a8b…","status":"QUEUED","ice_servers":[{"urls":"stun:stun.l.google.com:19302"}]}`.
   Every console then gets `{"type":"call.updated","id":"<alert>","call_id":"9a8b…","status":"QUEUED"}`.
2. Server → app: `{"type":"call.incoming","call_id":"9a8b…","emergency_id":"<alert>","ice_servers":[…]}`. When a track socket actually sends it, the status becomes **RINGING** (`call.updated` to every console). It is published before the `202` returns, so the app always sees it before the offer.
3. Console → server, right after the `202`: `{"type":"call.offer","id":"<alert>","call_id":"9a8b…","sdp":"v=0…"}`. The app receives it without the `id`: `{"type":"call.offer","call_id":"9a8b…","sdp":"v=0…"}`.
4. App → server:
   - to accept: `{"type":"call.answer","call_id":"9a8b…","sdp":"v=0…"}`. The call's dispatcher receives `{"type":"call.answer","id":"<alert>","call_id":"9a8b…","sdp":"v=0…"}`.
   - to decline: `{"type":"call.reject","call_id":"9a8b…"}`. The status becomes NO_ANSWER (`DECLINED`); the dispatcher receives `{"type":"call.reject","id","call_id"}` plus `call.updated`.
5. Both sides trickle ICE:
   - console sends `{"type":"call.ice","id","call_id","candidate":{"candidate":"candidate:…","sdpMid":"0","sdpMLineIndex":0}}`;
   - app sends `{"type":"call.ice","call_id","candidate":…}`;
   - the server relays each to the other side (same id rule as above).
6. Both peers send `call.connected` once their `RTCPeerConnection.connectionState === "connected"`:
   - console: `{"type":"call.connected","id","call_id"}`;
   - app: `{"type":"call.connected","call_id"}`.
   - After both: **IN_PROGRESS** (`answered_at`). `call.connected` is never relayed.
7. Hang up: `{"type":"call.hangup","call_id"[, "id"][, "reason":"ICE_FAILED"]}`.
   - The other peer receives the relayed `call.hangup`.
   - Status: COMPLETED if IN_PROGRESS (`ended_at`, `duration_sec`); NO_ANSWER `CANCELLED` before that; FAILED `ICE_FAILED` with that reason.
8. Server-side ends: `{"type":"call.hangup","call_id","reason":…}` goes to the app, and `{"type":"call.hangup","id","call_id","reason":…}` to the call's dispatcher, with reason:
   - `CITIZEN_OFFLINE` (QUEUED 5 s);
   - `NO_ANSWER` (30 s);
   - `ALERT_FINAL` (alert closed / cancelled / false alarm).
9. A frame that fails a check is dropped silently. Only the service log line `call frame dropped {frame_type, side, reason}` records it.
10. With `VOICE_PROVIDER=fake`: no `call.incoming` and every client frame is dropped (`fake_provider`). Only the `call.updated` sequence QUEUED → RINGING (+1 s) → IN_PROGRESS (+3 s) → COMPLETED (+8 s) arrives.

### Every `reason` value
- **Call status reasons** (in the `CALL_STATUS` event `detail.reason`, the `call status` log line and the server-sent `call.hangup`): `CITIZEN_OFFLINE`, `NO_ANSWER`, `DECLINED`, `CANCELLED`, `ICE_FAILED`, `ALERT_FINAL`. They are set only for NO_ANSWER and FAILED.
- **Drop reasons** (log only): `fake_provider`, `wrong_side`, `unknown_alert`, `not_current_call`, `call_not_active`, `not_call_dispatcher`, `not_reporter`.

### Switching `VOICE_PROVIDER` locally
- `compose.yaml` passes `VOICE_PROVIDER: ${VOICE_PROVIDER:-fake}` to every service.
- To switch, either set `VOICE_PROVIDER=webrtc` in your `.env`, or run `VOICE_PROVIDER=webrtc docker compose up -d emergency`. Only the emergency service uses it.
- Check it with `docker compose exec -T emergency printenv VOICE_PROVIDER`.
- Switch back with `docker compose up -d emergency` (with no variable set).
- `WEBRTC_ICE_SERVERS` must be a non-empty JSON list of objects with `urls` (string or list of strings). Anything else stops the service at start.

### Consumer factory
```python
# worker.emergency.archive
def build_archive_consumer(*, concurrency: int = 4,
                           repository: ArchiveRepository | None = None,   # default SqlArchiveRepository(ctx.engine)
                           trails: TrailStore | None = None) -> Consumer  # default RedisTrail(ctx.redis)
async def handle_archive(envelope, ctx, *, repository=None, trails=None) -> ArchiveWrite
def plan(envelope, entry_id, trail=None) -> ArchiveWrite       # pure; raises PermanentError
def scrub(fields) -> tuple[Mapping[str, str], bool]             # dead-letter copy without reporter_phone
# worker.emergency: register() reads EMERGENCY_ARCHIVE_CONCURRENCY (int ≥ 1) and EMERGENCY_PURGE_INTERVAL_S (> 0)
```
- **In tests:** `tests/support/emergency_harness.py` → `archive_worker(engine, redis, concurrency=4)` and `emergency_api(settings, voice_provider=…)`. The second is the real app with its call tick, called through `httpx.ASGITransport`.
- **Worker log line per event:** `emergency archive done {emergency_id, type, seq, entry_id, duration_ms, lag_ms, track_points}`.

### Measured archive lag
21 live events (AC2–AC4, worker running), from `occurred_at` (the `XADD`) to `COMMIT`:
- lag: **median 14.2 ms**, p95 44.8 ms, max 50.0 ms;
- handler time: median 11.2 ms, max 47.4 ms;
- backlog of 18 events after a worker restart: drained in about 100 ms.

### For P4-04 (console)
- Send `call.offer` right after the `202`.
- Show status only from `call.updated` (it goes to every console).
- `call.answer`, `call.reject`, `call.ice` and `call.hangup` arrive only on the calling dispatcher's sockets.
- A second dispatcher sees `409 CALL_IN_PROGRESS` while a call is QUEUED, RINGING or IN_PROGRESS.

### For P4-05 (app)
- Show the incoming-call sheet on `call.incoming`, and keep the `ice_servers` it carries.
- Answer only after `call.offer` arrives.
- Send `call.connected` once.
- Send `call.hangup {reason: "ICE_FAILED"}` when ICE fails.
