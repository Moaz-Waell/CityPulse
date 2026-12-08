# P4-01 — Completion Report

| Field | Value |
|---|---|
| Task | P4-01 — Emergency kernel + SOS Intake & Lifecycle controllers |
| Member | Moaz Wael (`Moaz-Waell`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | Part A `feat/P4-01-emergency-kernel` (PR #40, merged as `9df87bb`) · Part B `feat/P4-01-sos-lifecycle-api`: `8b07137` feature, `b764817` architect decisions, then the report commits |
| PR | Part A: https://github.com/Moaz-Waell/CityPulse/pull/40 (merged) · Part B: https://github.com/Moaz-Waell/CityPulse/pull/41 |
| Rebased on `origin/dev` at | `9df87bb` |
| Overall status | ✅ Complete |

## 1. Summary
- **Part A (merged, #40):** the emergency kernel every Phase 4 task codes against. It holds the alert model and views, the §19.5 state machine, pure call transitions, the 6 archive event types, the `emergency:dispatch` frames (including `call.hangup`), the ports, and the Redis Realtime Gateway. `RedisAlertStore.create` uses `WATCH` plus one `MULTI`; `mutate` uses `WATCH` with 5 retries; a shared 5 s "Redis down" memo makes failures fast. It also adds every §19.10 setting and a lifespan with `BACKGROUND_TASKS`.
- **Part B:** `POST /sos` checks the 10 240-byte limit on the raw body before JSON parsing, handles idempotency and the active-alert re-attach, and returns `503 SOS_UNAVAILABLE` when Redis is down. Panic audio has an upload URL and an attach call. There are the 6 lifecycle actions and the reads `GET /mine/active`, `/active`, `/{id}` and `/history`.
- `SqlHistoryReader` reads PostgreSQL as `emergency_svc` (SELECT only). It never selects `reporter_phone` and creates its engine on the first query.
- Every domain error becomes problem+json, and every 503 has `retryable: true` and `Retry-After: 5`. No response carries `reporter_phone` or `reporter_id`; every API test response is checked recursively.
- **Architect decisions applied (`b764817`):** history rows the reporter caused return `actor_id: null`, and `alert.updated` now carries `sub_type`.
- **QA 5.1:** 50 sequential `POST /sos` through the gateway gave **p50 52.1 ms / p95 55.4 ms**.

## 2. Files created / edited
Part A files are in PR #40. Part B:

| Path | Action | What changed |
|---|---|---|
| `backend/packages/emergency/src/emergency/domain/intake.py` | created | `SosService` (`submit`, `audio_upload_url`, `attach_audio`), `check_payload_size`, `SosRequest.canonical()` (hashed body), the `AudioSigner` port, errors `SOS_PAYLOAD_TOO_LARGE`, `IDEMPOTENCY_KEY_REUSED`, `SOS_UNAVAILABLE` |
| `backend/packages/emergency/src/emergency/domain/lifecycle.py` | created | `LifecycleService` (`act`, `mine_active`, `active`, `detail`, `search`), cursor codec (same format as civic §17) |
| `backend/packages/emergency/src/emergency/adapters/history_reader.py` | created | `SqlHistoryReader` (explicit columns, keyset paging, lazy engine, `hide_parameters`); history `actor_id` is `NULL` when it equals the alert's `reporter_id` (architect decision) |
| `backend/packages/emergency/src/emergency/adapters/audio_signer.py` | created | `PresignAudioSigner` (see "out of scope" below) |
| `backend/packages/emergency/src/emergency/api/sos.py` | created | `SOS Intake` router + `SizeLimitedRoute` (size check before parsing) |
| `backend/packages/emergency/src/emergency/api/lifecycle.py` | created | `Lifecycle` router (static paths before `/{id}`) |
| `backend/packages/emergency/src/emergency/api/deps.py` | created | services from `app.state`, `alert_id` path guard (non-UUID → 404), role aliases, `emergency_error_handler` |
| `backend/packages/emergency/src/emergency/api/schemas/{__init__,sos,lifecycle}.py` | created | DTOs |
| `backend/packages/emergency/src/emergency/main.py` | edited | Additive only: `install_services`, the `history`/`signer` test hooks, closing the history reader, the error handler, the 2 routers |
| `backend/packages/emergency/tests/api/{conftest,test_api_sos,test_api_lifecycle}.py` | created | 55 API tests on real Redis, with a `CheckedClient` that checks every JSON response for reporter data |
| `backend/packages/emergency/tests/test_history_reader.py` | created | 6 tests on real PostGIS, read as `emergency_svc` (incl. reporter rows → `actor_id` null, dispatcher row keeps its id) |
| `backend/packages/emergency/tests/test_emergency_app.py` | edited | The unknown-route test now uses `/nope/x/y` (see below) |
| `docs/api/openapi-emergency.json`, `frontend/web/src/shared/api/generated/openapi-emergency.ts` | regenerated | `export_openapi.py` + `npm run gen:api` |

**Kernel files:** one edit, allowed by the architect: `emergency/domain/dispatch.py`, where `alert_updated_frame` adds `"sub_type"` (string or null) right after `"branch"`. The kernel tests were updated to match: `test_kernel_dispatch.py` (exact field order), `test_kernel_state_machine.py` (frame dict) and `test_kernel_alert_store.py` (a reclassifying acknowledge publishes `sub_type: HEART_BREATHING`).

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `emergency/adapters/audio_signer.py` | `citypulse_common.presign` imports `boto3`, which import-linter contract 4 forbids in `*.domain`, indirect imports included. The audio use cases therefore need a domain port (`AudioSigner`) and an adapter, the same way civic does it with `PresignMediaSigner`. |
| `tests/test_emergency_app.py` (P0-02) | `GET /api/emergency/nope` now matches the new `GET /{id}` and correctly answers `404 EMERGENCY_NOT_FOUND` (R9). The test's intent, "a path no route matches → `404 NOT_FOUND`", is kept with `/nope/x/y`. |
| `tests/api/` subfolder | The API fixtures live in their own `conftest.py`, so the Part A `tests/conftest.py` stays untouched. Test files are still named `test_api_*.py`. |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | PR #40 CI: `backend ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅`; merged as `9df87bb` before Part B began. `lint-imports` 9 kept, `mypy --strict` clean. |
| AC2 | ✅ | §4: every verification command passes. OpenAPI JSON and generated TS are committed and current (the architect decisions changed no API schema). |
| AC3 | ✅ | Live: Sara `POST /sos` UNCLASSIFIED → `201 {status RECEIVED, priority P1, track_url}`. `XREVRANGE` shows `ALERT_RECEIVED` seq 1 with the full snapshot. `HGETALL` has all 26 §19.3 fields. Same key → 201 with an identical body. New key → `200` with the same alert. Ali → 201 with `reporter_kyc_status UNVERIFIED`. |
| AC4 | ✅ | Live: Dina acknowledge (AMBULANCE/HEART_BREATHING) 200 → dispatch 200 → on-scene 200 → close 200 (seq 6). Karim `dispatch` → `403 NOT_HANDLER`; Karim `acknowledge` → `409 ALREADY_HANDLED_BY_OTHER`. After close: not in `emergency:live`, `EXISTS emergency:active:<sara>` = 0, alert TTL 86399, last stream type `ALERT_CLOSED`. Second alert cancelled by Sara → 200. Third → `false-alarm {}` → `422 VALIDATION_FAILED`, then with a reason → 200. |
| AC5 | ✅ | 50 sequential `POST /sos` through the gateway (Sara, new key each, cancel after each, only the POST timed): **p50 52.1 ms, p95 55.4 ms** (min 46.6, max 56.4). The server-side `duration_ms` in the log line is about 2 ms. The script lived in the session scratchpad, never in the repo. |
| AC6 | ✅ | `docker compose stop redis` → `POST /sos` → `503`, `application/problem+json`, `code SOS_UNAVAILABLE`, `retryable: true`, `retry-after: 5` (through the gateway). Second call took **5 ms**. `docker compose start redis` and a wait past the 5 s memo → 3 × `201`. |
| AC7 | ✅ | `docker compose logs emergency \| grep -cE "\+20[0-9]{9}\|eyJ\|X-Amz-"` → **0**; grep for the test coordinates → **0**. The `sos received` line has only `emergency_id, branch, priority, outcome, duration_ms`. Rerun after `b764817` on the rebuilt container (AC3 and AC4 run live again): still **0** and **0**. |
| AC8 | ✅ | PR #41 CI: `backend ✅ · web ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅`; report written. |

## 4. Verification commands — real results
```text
cd backend
uv run ruff check . && uv run ruff format --check .      All checks passed! / 282 files already formatted
uv run mypy packages                                     Success: no issues found in 267 source files
uv run mypy --strict packages/emergency/src packages/emergency/tests   Success: no issues found in 46 source files
uv run lint-imports                                      Contracts: 9 kept, 0 broken.
uv run pytest packages/emergency/tests -q                283 passed
uv run pytest -q -m "not integration"   (CI form)        1255 passed, 1 skipped (worker CV test: no cv2, by design), 64 deselected
uv run pytest -q -m integration tests/integration        64 passed
uv run python scripts/export_openapi.py && git diff --stat ../docs/api
                                                         docs/api/openapi-emergency.json | 2380 +++- (13 routes; committed)
cd ../frontend/web && npm run gen:api && npm run typecheck   openapi-emergency.ts regenerated; tsc clean
npm run lint / npm test -- --run / npm run build         eslint clean / 27 files, 328 tests passed / built
docker compose up -d --build emergency && SMOKE_STRICT=1 make smoke
                                                         GET /api/emergency/openapi.json -> 200; GET /api/emergency/nope -> 404; smoke: done
XRANGE emergency.archive - + COUNT 3                     ALERT_RECEIVED, STATUS_CHANGED, ALERT_CLOSED
ZRANGE emergency:live 0 -1                               (empty: every live-test alert was closed or cancelled)
docker compose logs emergency | grep -E "\+20[0-9]{9}|eyJ|X-Amz-" | wc -l    0
```
OpenAPI check (R10): all 13 routes have a summary and one tag (`SOS Intake` / `Lifecycle`) and document their problem responses (`413`, `422`, `503`, `403`, `404`, `409` as applicable). `reporter_phone` and `reporter_id` appear nowhere in the document.

Numbers above are from the rerun after `b764817` (the architect decisions); `export_openapi.py` + `gen:api` showed no diff.

**PR CI:** Part A (#40): `backend ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅`. Part B (#41, run on `f012300`): `backend ✅ (2m49s) · web ✅ (55s) · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅`.

### 4b. Live verification by proxy
Not needed: Moaz ran the live checks (AC3 to AC7) on his own laptop.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Part A store tests would have been skipped in CI | I had marked them `integration`; CI runs the package tests with `-m "not integration"` | Removed the marker before #40 (civic's store tests carry none) |
| 2 | A Redis outage mid-transaction looked like a write conflict | redis-py raises `WatchError` when the connection dies after `WATCH` | The memo treats a `WatchError` caused by a connection error or timeout as Redis down (Part A, tested) |
| 3 | First strict smoke in Part A returned 503 for emergency | Smoke ran before uvicorn had finished starting | Rerun after the container was healthy → 200 |
| 4 | A 413 must come before JSON parsing, but FastAPI parses the body before dependencies run | FastAPI's request flow | `SizeLimitedRoute` reads the cached raw body first; a test sends 10 241 bytes of broken JSON and gets 413, not 422 |
| 5 | API test tokens got 401 | Test tokens lacked the `kid` header and staff tokens lacked the `phone` claim the guard requires | Fixed the test helper |
| 6 | `X-Amz-` showed up in captured logs at DEBUG | botocore logs its canonical request at DEBUG while signing | The service logs at INFO and the test asserts at INFO; see §6 #4 |
| 7 | The live script got 429 on login | Gateway login limit 10/min, burst 5 | Tokens cached in the scratchpad for 12 min, back-off on 429 |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | ~~History `actor_id` exposed the reporter's id on RECEIVED / CANCELLED rows~~ | **Decided by architect, fixed in `b764817`:** reporter rows return `actor_id: null`, dispatcher rows keep theirs | Docs sync of §19.5 in the Phase 4 wrap-up |
| 2 | ~~`alert.updated` had no `sub_type`~~ | **Decided by architect, fixed in `b764817`:** `sub_type` (string or null) right after `branch` | Docs sync of §19.7 and SAD Table 4.7 in the Phase 4 wrap-up |
| 3 | A malformed `{id}` gets 404 before the login check | It reveals only that the string isn't a UUID; real UUIDs are always checked for login first | **Decided (accepted)** by the architect |
| 4 | At `LOG_LEVEL=DEBUG`, botocore logs the presign canonical request (`X-Amz-*`) | Only when someone runs DEBUG | **Deferred to the Phase 4 wrap-up:** silence `botocore` below WARNING in `citypulse_common.logging`. Until then keep `LOG_LEVEL=INFO` |
| 5 | Retry count: §19.5 "retry up to 5 times" was built as 1 + 5 = 6 attempts | The member's note said "5 WatchErrors" | **Decided (accepted)** by the architect: 6 attempts stay |
| 6 | `SosService.submit(reporter, request, idem_key)` has no `raw_size` parameter (the task's signature had one) | None: the size check (`check_payload_size`) has to run in the route, before parsing | **Decided (accepted)** by the architect |

## 7. Manual human steps needed
- [ ] Push `feat/P4-01-sos-lifecycle-api` and open the Part B PR (the member does this).
- [ ] The live checks need the seed users' local password (compose default `SEED_USER_PASSWORD`).

## 8. Contract & architecture checks
- [x] Endpoints, fields and codes match SAD Table 4.5 and §19.4–19.5 (differences in §6 #1–#3)
- [x] `uv run lint-imports`: 9 kept
- [x] No secrets or PII in code, logs, fixtures or commits (AC7 grep 0; phone numbers in tests are `+2010000000NN` placeholders)
- [x] OpenAPI export and generated TS updated
- [x] Design System: n/a (no UI)
- [x] No AI attribution in any commit or PR text (checked with the CI pattern)
- [x] Commits authored by `Moaz Wael <moazwael.dev@gmail.com>` (GitHub login `Moaz-Waell`)

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs (SAD sections, diagrams, architecture.md) |
|---|---|---|
| Decided by architect: actor_id null for reporter rows; sub_type added to alert.updated. Docs sync for architecture.md §19.5 and §19.7 and SAD Table 4.7 goes in the Phase 4 wrap-up. | §6 #1 and #2 | architecture.md §19.5, §19.7; SAD Table 4.7 |

## 10. Notes for the next task / reviewer (P4-02, P4-03, P4-04, P4-05)

### Kernel signatures (`emergency.domain.ports`)
```python
class AlertStore(Protocol):
    async def create(self, alert: Alert, idem_key: str, body_hash: str) -> CreateResult: ...
    async def get(self, alert_id: str) -> Alert | None: ...
    async def get_active_for(self, user_id: str) -> Alert | None: ...
    async def active_ids(self) -> list[str]: ...                          # members of emergency:live
    async def last_point(self, alert_id: str) -> TrailPoint | None: ...   # LINDEX trail -1
    async def mutate(self, alert_id: str, fn: Callable[[Alert], Change]) -> Alert: ...

@dataclass(frozen=True)
class Change:
    fields: Mapping[str, Any] = {}               # Alert attribute -> value; never seq/id
    events: tuple[PendingEvent, ...] = ()        # store assigns seq alert.seq+1 .. +n
    messages: tuple[DispatchMessage, ...] = ()   # one PUBLISH each, in order
    final: bool = False                          # ZREM live, DEL pos/active, EXPIRE 24 h / 7 d
    def applied_to(self, alert: Alert) -> Alert: ...
    def then(self, other: Change) -> Change: ...

class CallSignalling(Protocol):    # P4-02 calls it, P4-03 implements it
    async def console_frame(self, alert_id: str, user_id: str, frame: Frame) -> None: ...
    async def citizen_frame(self, alert_id: str, user_id: str, frame: Frame) -> None: ...
    async def delivered(self, alert_id: str, call_id: str) -> None: ...
```
- `fn` runs again on every `WatchError` retry, so it must be pure. Compute `now` before calling `mutate`.
- `mutate` makes 6 attempts (1 + 5 retries), then raises `StoreBusy` (`503 SERVICE_UNAVAILABLE`). A missing hash raises `AlertNotFound` (404).
- `app.state`: `settings`, `realtime` (the shared `RealtimeRedis`), `alert_store`, `dispatch_bus`, `call_signalling` (a `NullCallSignalling` until P4-03), `sos_service`, `lifecycle_service`.
- Background tasks: `BACKGROUND_TASKS.append(task)` in `emergency/main.py`, where `async def task(app) -> None`.
- `EmergencyError` subclasses are mapped to problem+json automatically by `api/deps.emergency_error_handler` (`code`, `status`, `extras()`); P4-03's `AlertFinalError` and `CallInProgressError` already work.

### Building a `Change` for a call update (P4-03)
```python
from emergency.domain import call_state
now = datetime.now(UTC)
await store.mutate(alert_id, lambda a: call_state.request(a, call_id, dispatcher_id, now, settings.webrtc_ice_servers))
await store.mutate(alert_id, lambda a: call_state.delivered(a, call_id, now))
await store.mutate(alert_id, lambda a: call_state.connected(a, call_id, Side.CITIZEN, now, peers_connected=seen))
await store.mutate(alert_id, lambda a: call_state.expire(a, now, delivery_timeout_s=5, ring_timeout_s=30, ringing_since=t))
```
Each call function returns `NO_CHANGE` for a stale `call_id` (nothing is written). `request` raises `AlertFinalError` or `CallInProgressError`.

### Extras added in Part A, beyond the task text
1. **`AlertStore.last_point(alert_id)`**: `LINDEX emergency:trail:{id} -1`. `GET /active` builds `last_position` from it.
2. **`call_state.connected(..., peers_connected=frozenset[Side])` and `expire(..., ringing_since=datetime | None)`**: the §19.3 hash has no per-side "connected" flag and no RINGING time, so the caller (P4-03) keeps them. The ring timeout counts from `call_requested_at` when `ringing_since` is not given.
3. **GEO latitude clamp**: Redis GEO accepts only ±85.05112878°. An SOS is never refused, so only the `emergency:live` entry is clamped. The hash, trail and archive keep the real latitude.
4. **P1 for a branch with no sub-type**: §19.2 defines no default for, say, `POLICE` with `sub_type: null`; it is treated like panic.
5. **`WatchError` on a lost connection sets the memo**: redis-py raises `WatchError("A … occurred while watching …")` when the socket dies after `WATCH`. `RealtimeRedis.guard()` treats it as Redis down (memo + `RealtimeUnavailable`). A plain conflict still just retries.
6. **The dispatch subscriber needs its own Redis connection (P4-02)**: do not run the `emergency:dispatch` pub/sub listener on the shared client or inside `guard()`. With `socket_timeout=1.0`, a quiet channel times out every second, which would set the memo and turn every SOS into a 503. Use a separate connection with no socket timeout.
**`alert.updated` now has `sub_type`** (P4-02 / P4-04): `{"type":"alert.updated","id","status","branch","sub_type","priority","handled_by","seq"}`. History rows the reporter caused have `actor_id: null`.

Also from Part A: a server-sent `call.hangup` on a final alert carries `reason: "ALERT_FINAL"`. A final transition publishes, in order: `call.updated` + app `call.hangup`, then `call.hangup` to the call's dispatcher, then `alert.updated` + `status` + `close_citizen: 4000` last.

### Example JSON per endpoint (base `/api/emergency`)
- `POST /sos` (CITIZEN, header `Idempotency-Key: <uuid>`). Request: `{"branch":"AMBULANCE","sub_type":"HEART_BREATHING","location":{"lat":30.0444,"lng":31.2357,"accuracy_m":8},"client_time":"2026-12-07T18:00:00Z"}`. Response: `201 {"emergency_id":"5743…","status":"RECEIVED","priority":"P1","track_url":"/ws/emergency/5743…/track"}`. `200` (same shape, current status) when the citizen already has an active alert. Errors: `413 SOS_PAYLOAD_TOO_LARGE` · `422 VALIDATION_FAILED` / `IDEMPOTENCY_KEY_REUSED` · `503 SOS_UNAVAILABLE` (`Retry-After: 5`).
- `POST /{id}/audio-url` (owner) → `200 {"key":"sos/{id}/audio.m4a","url":"http://localhost:9000/media/emergency-media/sos/{id}/audio.m4a?X-Amz-…","method":"PUT","headers":{"Content-Type":"audio/mp4"},"expires_at":"…Z"}`. Errors: `403 NOT_ALERT_OWNER` · `404` · `409 ALERT_FINAL`.
- `POST /{id}/audio` `{"key":"sos/{id}/audio.m4a"}` → `204`. Errors: `403 NOT_ALERT_OWNER` · `422` (field `key`).
- `AlertView` (every lifecycle `200`): `{"id","branch","sub_type","priority","status","location":{"lat","lng"},"accuracy_m","reporter_kyc_status","handled_by","audio_available","seq","created_at","acknowledged_at","dispatched_at","on_scene_at","closed_at"}`.
- `POST /{id}/acknowledge` `{"branch":"AMBULANCE","sub_type":"HEART_BREATHING","priority":"P1"}` (all optional; an UNCLASSIFIED alert needs `branch`) → `AlertView`. `/dispatch`, `/on-scene`, `/close` take `{"note":"…"}` (optional). `/false-alarm` requires `{"reason":"…"}`. `/cancel` takes `{"reason":"…"}` (optional, citizen owner). Errors: `409 EMERGENCY_INVALID_TRANSITION` (+ `current_status`) · `409 ALREADY_HANDLED_BY_OTHER` · `403 NOT_HANDLER` / `NOT_ALERT_OWNER` · `422`.
- `GET /mine/active` → `200 {"alert":AlertView,"track_url":"/ws/emergency/{id}/track"}` or `204`.
- `GET /active` (DISPATCHER) → `[{"alert":AlertView,"last_position":{"lat","lng","acc","ts"},"signal_lost":false,"call":{"call_id","status"}|null}]`, newest first.
- `GET /{id}` (DISPATCHER, MANAGER) → `{"alert":AlertView,"history":[{"from_status","to_status","actor_id","changed_at"}],"calls":[{"id","status","requested_at","answered_at","ended_at","duration_sec"}],"audio_url":"…"|null}`.
- `GET /history?from&to&branch&status&limit&cursor` → `{"items":[AlertView],"next_cursor":"…"|null}` (window ≤ 90 days, default last 7; `limit` 1 to 100, default 20; bad cursor or window → 422).

### Redis commands to inspect an alert
```bash
R='docker compose exec -T redis sh -c'
$R 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli HGETALL emergency:alert:<id>'
$R 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli TTL emergency:alert:<id>'
$R 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli GET emergency:active:<user_id>'
$R 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli ZRANGE emergency:live 0 -1'
$R 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli LRANGE emergency:trail:<id> 0 -1'
$R 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli TTL emergency:pos:<id>'
$R 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli XREVRANGE emergency.archive + - COUNT 5'
```

### Measured QA 5.1 receipt (AC5)
50 sequential `POST /sos` through the gateway on Moaz's laptop: **p50 52.1 ms, p95 55.4 ms** (min 46.6, max 56.4). Server-side `duration_ms` is about 2 ms; the rest is the client and gateway round trip on Windows. The k6 evidence run is P7-01.
