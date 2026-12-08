# P4-02 — Completion Report

| Field | Value |
|---|---|
| Task | P4-02 — Emergency WebSockets: live tracking (`/track`) and Dispatcher Feed Hub (`/console`) + SOS simulator |
| Member | Zeyad Mohamed (`zeyadx911`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P4-02-emergency-websockets` @ `ed5d3d7` (code) + this report commit |
| PR | #44 — https://github.com/Moaz-Waell/CityPulse/pull/44 |
| Rebased on `origin/dev` at | `27246b2` (P3-06 #42; includes P4-01 #40 kernel and #41 SOS/lifecycle) |
| Overall status | ✅ Complete (all ACs met, PR CI green) |

## 1. Summary
- **Live Tracking Handler** `/ws/emergency/{id}/track`:
  - first-frame auth, then the access checks in order: `4404` unknown alert → `4403` not the reporter → final alert gets `status` + close `4000` → otherwise `ready {status, last_seq}`;
  - `gps` with a 2 s throttle per socket and `gps_batch` (≤ 50 points, never throttled), each stored with one `WATCH`ed `MULTI` (trail + `LTRIM`; the newest point only to `GEOADD`/`pos EX 15`/`PUBLISH position`). GPS never writes the alert hash;
  - `ack` after every 5th stored point;
  - app `call.*` frames go to `CallSignalling.citizen_frame`.
- **Dispatcher Feed Hub** `/ws/emergency/console`:
  - DISPATCHER/MANAGER only (`4403`), no `ready` frame;
  - console `call.*` frames go to `CallSignalling.console_frame(frame.id, …)`;
  - fan-out from one `emergency:dispatch` subscriber per process (its own Redis connection, back-off reconnect).
- **Hub delivery:**
  - each socket has one writer task and a queue capped at 100; a full queue closes the socket with `1013`;
  - `close_citizen` is a close marker queued after the frame;
  - `delivered()` is called only after `call.incoming` was actually sent (once per call).
- **Signal-lost sweep** (every 5 s): a compare-and-set on the hash's `signal_lost` field and the `PUBLISH` of `signal.lost`/`signal.back` happen in one `MULTI`, so each change is published exactly once. Redis errors are logged at most once a minute and the loop never stops.
- **Shared socket rules:** server `ping` every 20 s, 3 missed `pong`s close with `1001`; a frame over 16 KB (UTF-8 bytes) closes with `1009`; more than 20 malformed frames a minute closes with `1008`. Logs carry channel, alert id, close code and frame counts only.
- **`backend/scripts/simulate_sos.py`:** logs in, raises an SOS, walks from Tahrir with a pause and a `gps_batch` resume, supports `--answer-calls`, and stops on `4000`.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/emergency/src/emergency/domain/frames.py` | created | Inbound frame parsers (`parse_auth`, `parse_track`, `parse_console`) → typed frames or `None`. Call frames are rebuilt with only their §19.8 fields; `sdp`/`candidate`/token are kept out of `repr` |
| `backend/packages/emergency/src/emergency/domain/tracking.py` | created | `GpsThrottle`, `AckCounter`, `trail_point`, `in_seq_order`, `signal_change`; ports `TrackStore`, `SignalStore` (typing only) and `TrackResult`, `SignalState` |
| `backend/packages/emergency/src/emergency/adapters/realtime/tracking.py` | created | `RedisTrackStore.append` (`WATCH` hash, `HMGET status closed_at`, one `MULTI`) and `last_seq` (`LINDEX -1`) |
| `backend/packages/emergency/src/emergency/adapters/realtime/signal.py` | created | `RedisSignalStore.scan` (`ZRANGE live` + pipelined `EXISTS pos`/`HGET signal_lost`) and `set_signal` (CAS + `PUBLISH` in one `MULTI`) |
| `backend/packages/emergency/src/emergency/adapters/realtime/pubsub.py` | created | `listen_dispatch`: own connection, no socket timeout, `health_check_interval` 15 s, back-off 0.5 → 10 s |
| `backend/packages/emergency/src/emergency/api/ws_auth.py` | created | `authenticate` (5 s → `4408`, bad → `4401`, > 16 KB → `1009`, keys not loaded → `1013`), close codes, `CONSOLE_ROLES` |
| `backend/packages/emergency/src/emergency/api/ws_hub.py` | created | `Conn` (bounded queue, the only writer), `WsHub` (registry, `deliver`, `call_incoming_sent`), `serve` (reader/pinger/writer), `log_closed` |
| `backend/packages/emergency/src/emergency/api/track_ws.py` | created | Live Tracking Handler route |
| `backend/packages/emergency/src/emergency/api/console_ws.py` | created | Dispatcher Feed Hub route, `sweep_once`, `signal_sweep` background task |
| `backend/packages/emergency/src/emergency/main.py` | edited | P4-02 lines only: imports, `install_websockets` (`app.state.ws_hub`, `track_store`, `signal_store`), `dispatch_listener`, two `BACKGROUND_TASKS.append`, two `include_router` |
| `backend/scripts/simulate_sos.py` | created | Dev simulator (R9) |
| `backend/packages/emergency/tests/test_frames.py` | created | Frame parsing table (58 cases) |
| `backend/packages/emergency/tests/test_tracking_rules.py` | created | Throttle, ack cadence, batch order, sweep decision |
| `backend/packages/emergency/tests/ws/conftest.py` | created | WebSocket harness (real `redis:8.10`, signed tokens, receive with timeout, `FakeCalls`) |
| `backend/packages/emergency/tests/ws/test_ws_track.py` | created | 25 track-channel tests |
| `backend/packages/emergency/tests/ws/test_ws_console.py` | created | 14 console, sweep, signal-store and listener tests |
| `backend/packages/emergency/tests/ws/test_ws_hub.py` | created | 6 hub/socket-loop unit tests with a fake socket |
| `docs/m3/reports/P4-02_REPORT.md` | created | This report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/emergency/tests/test_kernel_lifespan.py` | The kernel test `test_background_task_list_starts_empty` asserted `BACKGROUND_TASKS == []`. R6 and §3.1 require P4-02 to append two tasks, so it failed by design. I replaced it with an order-independent check (`dispatch_listener` and `signal_sweep` are in the list, each once), so P4-03's call-timer append will not break it. **Moaz: please confirm.** |
| `backend/packages/emergency/tests/ws/` (folder) | The scope fence says `tests/test_ws_*.py`. The WS tests need a shared harness, and with `--import-mode=importlib` a helper module cannot be imported by sibling test files, so the harness is a `conftest.py` in a `tests/ws/` subfolder. The file names keep the `test_ws_*` pattern. |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | ruff and format clean; `mypy packages` "no issues found in 287 source files"; `lint-imports` "9 kept, 0 broken"; emergency 392 passed; integration 64 passed (§4) |
| AC2 | ✅ | Console client (scratch, Dina) during `simulate_sos.py --citizen sara --points 40 --pause-after 10 --pause-s 20`: `alert.new` at 22:13:34.124; `position` every ~3 s; last pre-pause point sent 22:14:01.265 → `signal.lost` 22:14:16.700 (**15.4 s**); batch `11..17` sent 22:14:25.328 → `position` (newest point) 22:14:25.340 → `signal.back` 22:14:26.711. `LLEN emergency:trail:b3bd3547-…` = **41**. Hash `seq` stayed `1` (GPS never wrote the hash) |
| AC3 | ✅ | Simulator re-attached with `--linger -1`; Dina via REST: acknowledge → dispatch → on-scene → close. Simulator printed `status` ACKNOWLEDGED (22:16:26.203), DISPATCHED (…29.265), ON_SCENE (…32.326), CLOSED (…35.392), then `socket closed code=4000` and stopped |
| AC4 | ✅ | 20 live `position` frames, latency = console receive wall clock − frame `ts` (the simulator stamps `ts` right before sending; same laptop clock). ms: 18.1, 12.9, 10.7, 9.5, 42.8, 8.4, 7.3, 7.7, 7.3, 13.1, 9.0, 13.2, 8.7, 12.6, 12.8, 14.1, 11.1, 9.4, 10.5, 11.8 → **min 7.3 · p50 10.9 · p95 19.4 · max 42.8 ms** (< 1 s). The batch's newest point (old `ts`, 3019.5 ms) is excluded |
| AC5 | ✅ | `docker compose logs emergency \| grep -E "\+20[0-9]{9}\|eyJ\|\"lat\"\|candidate\|sdp" \| wc -l` → **0** after AC2–AC4 and the `--answer-calls` run |
| AC6 | ✅ | `gh pr checks 44`: Graphify pass 2m3s · agent-docs pass 8s · backend pass 3m48s · no-ai-attribution pass 6s · protected-docs pass 8s |

## 4. Verification commands — real results
```text
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
  All checks passed!
  303 files already formatted
  Success: no issues found in 287 source files
  Contracts: 9 kept, 0 broken.

uv run pytest packages/emergency/tests -q
  392 passed in 69.80s
  (tests/ws alone looped 8× after the last test change: 45 passed every run)

uv run pytest tests/integration -q
  64 passed in 68.57s

uv run python scripts/export_openapi.py --check        # WS routes are not in OpenAPI
  OpenAPI files up to date: identity, civic, emergency

cd .. && docker compose up -d --build emergency && SMOKE_STRICT=1 make smoke
  (make is not installed in this Git Bash, so I ran `bash infra/scripts/smoke.sh`, which is what `make smoke` runs)
  First run: FAIL "CSP img-src does not allow http://localhost:9000", because the gateway container was an
  older build. Rebuilt the whole stack (`docker compose up -d --build`). The next strict run, right after
  startup, failed once more (a service was not yet 200). Then: exit=0, "smoke: done", all containers
  healthy, CSP img-src allows http://localhost:9000

cd backend && uv run python scripts/simulate_sos.py --citizen sara --points 40 --pause-after 10 --pause-s 20
  SOS created: id=b3bd3547-cbcd-41ab-9b50-0da7c37e463c status=RECEIVED
  recv ready status=RECEIVED last_seq=0
  recv ack seq=5 / 10 / 17 (batch 11..17) / 20 / 25 / 30 / 35 / 40; pings answered
  socket closed code=1000 (linger end)

docker compose logs emergency | grep -E "\+20[0-9]{9}|eyJ|\"lat\"|candidate|sdp" | wc -l
  0
```

**PR CI** (`gh pr checks 44`):
```text
Graphify	pass	2m3s	https://app.graphify.com/moaz-s-workspace-adca1b/reviews?run=410317cf-6f01-4926-8961-1695f6e22d6d	
agent-docs	pass	8s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47933597259/job/147028222902	
backend	pass	3m48s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47933597223/job/147028221868	
no-ai-attribution	pass	6s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47933597259/job/147028222800	
protected-docs	pass	8s	https://github.com/Moaz-Waell/CityPulse/actions/runs/47933597259/job/147028222309	
```

### 4b. Live verification by proxy
Not needed: this was live-checked on Zeyad's own laptop (task: "Live check by Zeyad").

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Intermittent `concurrent.futures.CancelledError` in WS test teardown (about 1 in 15 suite runs) | Starlette's `TestClient` session exit sends `websocket.disconnect` and cancels the app task right away, so the cancel sometimes landed while the handler was still finishing | The harness now closes each socket and waits until the hub has no registered sockets before the session exits. `test_serve_propagates_cancellation_and_stops_its_tasks` shows that `serve` itself never swallows a cancel. The 12× and 8× loops are clean |
| 2 | A GPS point racing a final transition could re-add the alert to `emergency:live` after the final `MULTI` removed it | A plain `HGET status` followed by a separate `MULTI` leaves a window | `append` `WATCH`es the alert hash. A status change makes the `EXEC` fail, and it re-checks (3 retries, then `busy`: not stored, no ack, the app resends) |
| 3 | `--answer-calls` cannot be tested end to end yet | `POST /{id}/call` is P4-03 | Injected a `call.incoming` `DispatchMessage` with `redis-cli PUBLISH`: the simulator printed `recv call.incoming call_id=manual-call-1` → `sent call.reject` |
| 4 | Simulator started at `seq` 1 after a re-attach (`ready.last_seq` = 40) | Not resumed from `ready` | It now waits for `ready` and continues at `last_seq + 1`, like the app |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Source conflict:** the sweep `HSET`s `signal_lost` on the alert hash outside `AlertStore.mutate`. CLAUDE.md §14 says "never write the alert hash … anywhere else"; task §3.1 and architecture §19.8 explicitly give this write to `signal.py`. I followed the task (higher precedence) | No `seq` bump and no archive event for `signal_lost` (it is transient realtime state). A concurrent `mutate` only sees a `WatchError` and retries | Architect: add "except the sweep's `signal_lost` flag" to CLAUDE.md §14 in the Phase 4 wrap-up |
| 2 | `signal.lost`/`signal.back` are published inside the sweep's CAS `MULTI` (still on `emergency:dispatch`), not via `DispatchBus.publish` | None for clients. This makes "published once" exact: a separate publish after the flip could be lost or doubled | Accept, or reword R6 |
| 3 | Close code `1013` has two extra uses: Redis down when the track socket connects (alert lookup), and JWKS not loaded yet at auth | Clients must treat `1013` as "reconnect with back-off", **not** as an auth failure or logout | P4-04/P4-05: handle `1013` like a network drop (see §10) |
| 4 | Pub/Sub has no replay: messages published while this process's subscriber is reconnecting are lost | A console can miss a frame during a Redis blip | Already covered by the SAD rule "console reconnects and calls `GET /active`". Nothing extra |
| 5 | The `gps` throttle is per socket (accepted deviation): the first `gps` after a reconnect is always accepted | At most one extra point per reconnect | None |
| 6 | Small race at track connect: `ready` is queued before the socket joins the hub, so a status change in that gap is not pushed | The app may show a status one step old until the next change (it also reads `GET /mine/active`) | Acceptable for M3 |

## 7. Manual human steps needed
None. (`make` is missing from this Git Bash. `bash infra/scripts/smoke.sh` is the same thing.)

## 8. Contract & architecture checks
- [x] Frames and close codes match SAD Tables 4.6/4.7 and §19.8. Additions are listed in §6: `1013` extra uses, and `1009`/`1008`/`1001` per R7
- [x] `uv run lint-imports` 9 kept. The Protocols are in `domain/tracking.py`, so `api` never imports `adapters`; `main` wires them
- [x] No secrets or PII in code, logs, fixtures or commits (AC5 grep 0). Tests use fake `+20100000000x` seed-style numbers only. The simulator never prints the phone, token or coordinates
- [x] OpenAPI unchanged (WebSocket routes are not in OpenAPI); `export_openapi.py --check` up to date
- [x] n/a — no UI
- [x] No AI attribution in any commit (scan of `origin/dev..HEAD` messages: 0 hits)
- [x] Commits authored by `zeyadx911`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| CLAUDE.md §14: allow the sweep's `signal_lost` write outside `mutate` | Already required by §19.8 and the P4-02 task | CLAUDE.md §14, architecture §19.3 |
| Document close code `1013` (try again later) for the two WS channels | Used for slow consumers (R7), Redis down at connect and JWKS not loaded | SAD Table 4.6/4.7 notes, architecture §19.8 |
| Document that `ack.seq` is the newest `seq` of the frame that crossed a multiple of 5 (one `ack` per frame) | A batch can cross several multiples; one `ack` with the max `seq` is enough because the whole frame was stored in one `MULTI` | architecture §19.8 |

## 10. Notes for the next task / reviewer (P4-03, P4-04, P4-05)

### Frames, server → app (`/ws/emergency/{id}/track`)
```json
{"type":"ready","status":"RECEIVED","last_seq":0}
{"type":"ack","seq":10}
{"type":"status","status":"DISPATCHED","at":"2026-12-07T22:16:29.263Z"}
{"type":"ping"}
{"type":"call.incoming","call_id":"…","emergency_id":"…","ice_servers":[{"urls":"stun:stun.l.google.com:19302"}]}
{"type":"call.offer","call_id":"…","sdp":"…"}            // relayed by P4-03
{"type":"call.ice","call_id":"…","candidate":{…}}         // relayed by P4-03
{"type":"call.hangup","call_id":"…","reason":"ALERT_FINAL"}
```
### Frames, app → server
```json
{"type":"auth","token":"<access JWT>"}                    // first frame, within 5 s
{"type":"gps","seq":42,"lat":30.0444,"lng":31.2357,"acc":8,"spd":1.4,"hdg":90,"ts":"2026-12-07T22:13:34.165Z"}
{"type":"gps_batch","points":[{gps…}, … ≤ 50]}             // >50 → whole frame dropped
{"type":"pong"}
{"type":"call.answer","call_id":"…","sdp":"…"}  {"type":"call.reject","call_id":"…"}
{"type":"call.ice","call_id":"…","candidate":{…} | "…"}  {"type":"call.hangup","call_id":"…","reason":"ICE_FAILED"?}
{"type":"call.connected","call_id":"…"}
```
- `gps`: `seq` int ≥ 0, `lat` −90..90, `lng` −180..180, `acc` ≥ 0 or absent, `ts` ISO 8601 **with an offset** (`Z`). `spd`/`hdg` are accepted but not stored. One bad point drops the whole `gps_batch`.
- **Resume after a reconnect:** read `ready.last_seq` and send the buffered points with `seq > last_seq` as `gps_batch` chunks of ≤ 50.
- **`ack`:** one `ack` per frame that crossed a multiple of 5, carrying that frame's newest `seq`. Cut the buffer up to it.

### Frames, server → console (`/ws/emergency/console`; no `ready`)
```json
{"type":"alert.new","alert":{"id","branch","sub_type","priority","status","location":{"lat","lng"},"reporter_kyc_status","created_at"}}
{"type":"alert.updated","id","status","branch","sub_type","priority","handled_by","seq"}
{"type":"position","id":"…","lat":30.045,"lng":31.2357,"acc":6.0,"ts":"2026-12-07T22:13:37.180Z"}
{"type":"signal.lost","id":"…","last_ts":"2026-12-07T22:14:01.265000Z"}
{"type":"signal.back","id":"…"}
{"type":"call.updated","id","call_id","status"}           // every console
{"type":"call.answer|call.reject|call.ice|call.hangup", "id", "call_id", …}  // only console_to
{"type":"ping"}
```
### Frames, console → server
`auth`, `pong`, `call.offer {id, call_id, sdp}`, `call.ice {id, call_id, candidate}`, `call.hangup {id, call_id, reason?}`, `call.connected {id, call_id}`. `id` must be a UUID; anything else is dropped.

### Close codes this service sends
| Code | When | Client action |
|---|---|---|
| `4000` | Alert final (after the `status` frame) | App: stop tracking and the foreground service, show the final screen |
| `4401` | Missing, malformed or invalid/expired token in the first frame | Refresh the token, then reconnect |
| `4403` | Track: not the alert's reporter. Console: role is not DISPATCHER/MANAGER | Don't retry |
| `4404` | Track: unknown/expired alert (or not a UUID); hash gone mid-session | Stop; re-read `GET /mine/active` |
| `4408` | No auth frame within 5 s | Reconnect |
| `1001` | 3 pings without a `pong` | Reconnect (back-off) |
| `1008` | More than 20 malformed/unknown frames in 60 s | Fix the client |
| `1009` | A frame over 16 384 UTF-8 bytes | Fix the client (keep batches ≤ 50) |
| `1013` | Send queue full (slow client), Redis down at connect, or JWKS not loaded yet | **Reconnect with back-off. Not a logout** |

### `CallSignalling` call sites (P4-03)
- `api/track_ws.py` → `on_frame`: `await app.state.call_signalling.citizen_frame(alert_id, user_id, frame)` for every valid app `call.*` frame. `frame` is the cleaned dict (only §19.8 fields), with no `id`.
- `api/console_ws.py` → `on_frame`: `await app.state.call_signalling.console_frame(frame["id"], user_id, frame)` for every valid console `call.*` frame. `frame` keeps `id`.
- `api/ws_hub.py` → `WsHub.call_incoming_sent`: `await …delivered(alert_id, call_id)` after a writer **sent** `call.incoming` on a track socket. It runs once per `(alert_id, call_id)` per process (memory of the last 1 024), and never runs when no app socket is open.
- `call_signalling` is read from `app.state` **at call time**, so P4-03 can set `app.state.call_signalling` in the lifespan after `install_realtime`. Exceptions it raises are logged by type only; the socket stays open.
- To send frames, P4-03 publishes `DispatchMessage`s (via `dispatch_bus`/`mutate`). The hub routes `citizen` to the alert's track sockets and `console` to `console_to` or everyone. P4-02 never inspects call state.

### Simulator
```bash
cd backend
uv run python scripts/simulate_sos.py --citizen sara|nour|ali --branch AMBULANCE --sub-type HEART_BREATHING \
    --points 40 --pause-after 10 --pause-s 20 [--gateway http://localhost:8080] \
    [--answer-calls] [--linger 10 | --linger -1] [--cancel]
```
- **Password:** `SEED_USER_PASSWORD`, falling back to the local default.
- **Re-attach:** a citizen with an active alert re-attaches (`200`) and continues after `ready.last_seq`.
- **`--answer-calls`:** replies `call.reject` to `call.incoming`, which is handy for P4-03 NO_ANSWER/DECLINED checks without a phone.
- **`--linger -1`:** waits for `4000` (AC3 style).
- **`--cancel`:** cancels the alert at the end, so the next run starts fresh.
- **Output:** each sent point prints `t=<epoch ms>` for latency checks.

### Measured console latency (AC4)
20 live `position` frames through the gateway on Zeyad's laptop: **min 7.3 · p50 10.9 · p95 19.4 · max 42.8 ms**. Signal lost was detected 15.4 s after the last point (the 15 s `pos` TTL plus at most one 5 s sweep).

### Test harness tips
- **Running the app:** `tests/ws/conftest.py` → `ws_env(**settings)` builds the app on the kernel `redis_server`. `env.alert()` creates alerts through the real store; `env.recv(ws, timeout)` reads one frame with a timeout; `env.close_code(ws)` reads until the server closes.
- **Fake signalling:** set `app.state.call_signalling = FakeCalls()` after startup.
