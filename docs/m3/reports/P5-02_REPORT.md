# P5-02 — Completion Report

| Field | Value |
|---|---|
| Task | P5-02 — Civic Feedback: confirm + 2-axis rating, disputes with a fresh photo, manager decision; worker timers `CLOSED_AUTO` (72 h) and the 5-minute materialized-view refresh; all Phase 5 push texts |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P5-02-civic-feedback` @ `02ef35f` (code), report commits on top |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/56 |
| Rebased on `origin/dev` at | `81f0cfd` (P4-06, #54; contains P5-01 A #52 and B #53) |
| Overall status | ✅ Complete (CI results in §4) |

## 1. Summary
- **Feedback API (tag `Feedback`, FR-11, FR-12):**
  - `POST /tickets/{id}/confirmation` (RESOLVED → CLOSED_VERIFIED + `ratings` row on the resolving work order) and `POST /tickets/{id}/disputes` (RESOLVED → DISPUTED_ESCALATED + `DISPUTE` media row + `OPEN` dispute, no push).
  - `GET /disputes` (MANAGER; before / after / dispute photos as presigned GETs; one page query + one photo query).
  - `POST /disputes/{id}/decision` (ACCEPT → REOPENED with `resolved_at` cleared; REJECT → CLOSED_BY_MANAGER; audit `DISPUTE_ACCEPTED` / `DISPUTE_REJECTED`).
- **Check order = §20.4.** The DTOs check only types and required fields. Ratings 1–5, comment ≤ 500, reason 1–500 and the media key are checked by the use case **after** `404 TICKET_NOT_FOUND` / `403 NOT_TICKET_REPORTER` (decision: after `404 NOT_FOUND`). OpenAPI still shows the limits (`json_schema_extra`).
- **Kernel extended only by subclassing:** `FeedbackTx(TicketTx, Protocol)` and `SqlFeedbackTx(SqlTicketTx)`, wired as `SqlUnitOfWork(db, SqlFeedbackTx)`. Pushes go through `PushOutbox` and are flushed after the `uow.begin()` block. `pushes_for_move(..., decision="ACCEPTED"|"REJECTED")` gets the mapped value, never the API's `ACCEPT`/`REJECT`. No kernel file and no migration touched.
- **Worker timers (`worker.civic`, `civic_svc` pool, both `run_on_start`):** `civic.auto_close` (≤ 200 per run, each ticket in its own transaction through `TicketTx.move(AUTO_CLOSE)` as SYSTEM, skip if no longer RESOLVED, `TICKET_UPDATED` to every subscriber) and `civic.refresh_views` (`REFRESH MATERIALIZED VIEW CONCURRENTLY` heatmap then response times, `SET LOCAL statement_timeout = '60s'`, a failing view does not stop the next). One log line per run / view with `duration_ms`.
- **R7:** `en` + `ar` texts for `WORK_ORDER_ASSIGNED`, `WORK_ORDER_CANCELLED`, `TICKET_RESOLVED`, `TICKET_REJECTED`, `TICKET_UPDATED` (body by `status`), `DISPUTE_DECIDED` (body by `decision`). The registry test now asserts `set(PUSH_TEMPLATES) >= notifications.ALL_TEMPLATES`. The P5-01 pushes that were dead-lettered in P5-01 §B4b now render (§4b).

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/domain/feedback_service.py` | created | `FeedbackTx`, `DisputeReader` ports; `Dispute`, `DisputeRow`, `DisputeItem`, `DisputePage` read models; `FeedbackService` (confirm, dispute, list, decide); input checks |
| `backend/packages/civic/src/civic/adapters/feedback_repository.py` | created | `SqlFeedbackTx(SqlTicketTx)`, `SqlDisputeQueries`, and the timers' SQL `SqlAutoCloseQueries`, `SqlViewRefresher` (kept in this in-scope file instead of a new adapter file) |
| `backend/packages/civic/src/civic/api/feedback.py` | created | 4 routes, tag `Feedback` |
| `backend/packages/civic/src/civic/api/schemas/feedback.py` | created | `ConfirmationIn`, `DisputeIn`, `DecisionIn`, `DisputeOut`, `DisputeItem` (+ `DisputeTicketOut`, `DisputePhotosOut`), `DisputePage` |
| `backend/packages/civic/src/civic/main.py`, `api/deps.py` | edited | P5-02 wiring lines only (`SqlUnitOfWork(db, SqlFeedbackTx)`, service, router, one state attribute + getter) |
| `backend/packages/civic/tests/test_feedback_service.py` | created | 53 unit tests on fakes, one per §20.4 branch |
| `backend/packages/civic/tests/test_feedback_repository.py` | created | 10 tests on PostGIS as `civic_svc` (resolving work order, unique races, dispute lock blocking, page/cursor/photos, auto-close 71 h 59 min / 72 h 1 min boundary, 200 cap, both refreshes twice) |
| `backend/packages/civic/tests/test_api_feedback.py` | created | 32 API tests (guards, problem shapes incl. `current_status`, order, OpenAPI) |
| `backend/packages/worker/src/worker/civic/{timers,auto_close,views}.py` | created | R5, R6 |
| `backend/packages/worker/src/worker/civic/__init__.py` | edited | registers the two timers (one shared `RedisCivicNotifier`) |
| `backend/packages/worker/src/worker/identity/notify/templates.py` | edited | 6 name constants + texts (`TICKET_UPDATE_TEXTS`, `DISPUTE_DECISION_TEXTS`) |
| `backend/packages/worker/tests/civic/test_civic_templates.py` | edited | `>= notifications.ALL_TEMPLATES` |
| `backend/packages/worker/tests/civic/test_civic_workflow_templates.py` | created | every push the kernel can build renders in `en` and `ar` |
| `backend/packages/worker/tests/civic/test_civic_timers.py` | created | 26 timer/settings tests |
| `backend/tests/integration/test_civic_feedback_loop.py` | created | R8 |
| `compose.yaml` | edited | worker `CIVIC_AUTO_CLOSE_INTERVAL_S`, `CIVIC_AUTO_CLOSE_AFTER_S`, `CIVIC_MV_REFRESH_INTERVAL_S` with compose defaults |
| `.env.example` | edited **by the member by hand** (commit `f1553d2`) | the three settings. The agent's file rules deny reading or editing `.env*`, so Youstina added the lines herself |
| `docs/api/openapi-civic.json`, `frontend/web/src/shared/api/generated/openapi-civic.ts` | regenerated | after the final rebase (export recipe + `npm run gen:api`) |
| `docs/m3/reports/P5-02_REPORT.md` | created | this report |

### Out-of-scope edits (approved by the member)
| Path | Why it was necessary |
|---|---|
| `backend/tests/support/civic_feedback_fakes.py` | Edit the tests needed: in-memory `FeedbackTx` / unit of work / dispute reader / signer built on the P5-01 fakes. `--import-mode=importlib` cannot import a sibling test module |
| `backend/packages/worker/tests/test_registry.py` | `test_civic_registers_intake_consumer` asserted `reg.timers == []`; it now asserts the two civic timers (name, 300 s, `run_on_start`) |
| `backend/packages/worker/tests/test_worker_lifecycle.py` | the "worker started" line lists the timers; the expectation now includes `civic.auto_close`, `civic.refresh_views` |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 every R1–R4 branch in §20.4 order, problem shapes incl. `current_status` | ✅ | `test_feedback_service.py` (each refusal test also fails every later check), `test_api_feedback.py::test_confirmation_errors_in_order`, `test_dispute_errors_in_order`, `test_decision_errors`, `test_*_is_409*` (`current_status`) |
| AC2 timers | ✅ | `test_feedback_repository.py::test_auto_close_threshold_boundary` (71 h 59 min not due, 72 h 1 min due), `test_auto_close_takes_at_most_limit` (201 → 200); `test_civic_timers.py::test_a_ticket_changed_after_the_selection_is_skipped`, `test_at_most_200_per_run_with_the_configured_age`, `test_refresh_runs_both_views_in_order`, `test_a_failing_first_view_does_not_stop_the_second` |
| AC3 R8 + whole integration folder | ✅ | `tests/integration/test_civic_feedback_loop.py` passed; `pytest tests/integration -q` → 74 passed |
| AC4 static, no revision | ✅ | ruff, format, mypy, `lint-imports` "9 kept"; no file under `migrations/` |
| AC5 live | ✅ | §4b (Youstina's laptop, Docker only) |
| AC6 generated files current | ✅ | regenerated after the final rebase (`origin/dev` = `81f0cfd`) and committed (`02ef35f`) |
| AC7 PR CI | ✅ | #56: backend, web, agent-docs, protected-docs, no-ai-attribution all pass (§4) |

## 4. Verification commands — real results
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed! · 349 files already formatted · Success: no issues found in 326 source files · Contracts: 9 kept, 0 broken.

$ uv run pytest packages/civic/tests packages/worker/tests -q
1071 passed, 1 skipped   (first run: 1 failed = test_worker_lifecycle timer list, fixed, see §5 #3)

$ uv run pytest tests/integration -q
74 passed in 49.84s

$ uv run pytest packages -q          (full, no -k filter)
2018 passed, 1 skipped in 159.98s
(The two known Windows-only timing tests, test_api_intake.py::test_redis_down_second_intake_is_fast_and_leaves_no_future
 and test_category_fallback.py::test_fifty_timed_out_reads_leak_no_connection, passed in this run; not edited.)

$ cd .. && make openapi && git diff --stat docs/api      (recipe run directly: no `make` in Git Bash)
wrote docs/api/openapi-{identity,civic,emergency}.json
docs/api/openapi-civic.json | 910 +++++++-- (851 insertions, 59 deletions = diff realignment around the new schemas)

$ cd frontend/web && npm ci && npm run gen:api && git diff --stat src/shared/api/generated && npm run typecheck
openapi-civic.ts | 535 +++ · tsc -b --noEmit OK
also: npm run lint (0 warnings) · npm test -- --run → 36 files / 466 tests passed · npm run build → built

$ CIVIC_AUTO_CLOSE_AFTER_S=120 CIVIC_AUTO_CLOSE_INTERVAL_S=300 CIVIC_MV_REFRESH_INTERVAL_S=300 docker compose up -d --build && SMOKE_STRICT=1 bash infra/scripts/smoke.sh
all services healthy · smoke: done
worker started: "timers": ["dlq-trim", "civic.auto_close", "civic.refresh_views", "emergency.purge_phone"]

$ docker compose logs worker | grep -E "civic\.(auto_close|refresh_views)" | tail -5
{"ts": "2026-12-10T13:46:20.273Z", … "msg": "civic.refresh_views view refreshed", "timer": "civic.refresh_views", "view": "mv_response_times", "duration_ms": 15.2}
{"ts": "2026-12-10T13:51:20.364Z", … "msg": "civic.refresh_views view refreshed", "timer": "civic.refresh_views", "view": "mv_defect_heatmap", "duration_ms": 82.2}
{"ts": "2026-12-10T13:51:20.395Z", … "msg": "civic.refresh_views view refreshed", "timer": "civic.refresh_views", "view": "mv_response_times", "duration_ms": 19.1}
{"ts": "2026-12-10T13:51:20.404Z", … "msg": "civic.auto_close run", "timer": "civic.auto_close", "count": 1, "duration_ms": 182.8}
(first auto_close run at start: 13:46:20.213Z count 0, duration_ms 27.6)
```

**PR CI (#56, https://github.com/Moaz-Waell/CityPulse/pull/56, head `f7be295`):**
| Check | Result | Time |
|---|---|---|
| backend | ✅ pass | 4m6s |
| web | ✅ pass | 57s |
| agent-docs | ✅ pass | 7s |
| protected-docs | ✅ pass | 5s |
| no-ai-attribution | ✅ pass | 11s |
| Graphify Formal Verification | skipped (external, not configured) | — |

### 4b. Live verification (AC5) — run by Youstina's agent on her laptop, Docker only (no emulator)
Stack: `CIVIC_AUTO_CLOSE_AFTER_S=120 CIVIC_AUTO_CLOSE_INTERVAL_S=300 CIVIC_MV_REFRESH_INTERVAL_S=300 docker compose up -d --build` at `3188560`. All requests through the gateway `http://localhost:8080`. RESOLVED tickets come from the real P5-01 flow (not psql). Logins use the member's seed password, read from a local file that was deleted when the run ended. Tokens, presigned URLs and the password were never printed. Phone numbers are masked. The photos are a generated 1×1 JPEG.

| Step | Result |
|---|---|
| Sara confirms 5/4 right after completion | ✅ `201`, `CLOSED_VERIFIED` |
| Dispute with a presigned `DISPUTE` upload | ✅ `201`; second dispute → `409 DISPUTE_EXISTS` |
| Mona `GET /disputes` shows 3 photo URLs that open | ✅ before / after / dispute → `200 image/jpeg` each; no `reporter_id` / `raised_by` / `decided_by` / phone in the body |
| ACCEPT → REOPENED | ✅ `200 ACCEPTED`; ticket `REOPENED`, `resolved_at` null |
| Third RESOLVED ticket left alone → `CLOSED_AUTO` | ✅ after 281 s; last history `RESOLVED → CLOSED_AUTO`, `actor_role=SYSTEM` |
| Timer log lines with `duration_ms` | ✅ see §4 |
| P5-01 pushes now render (P5-01 §B7) | ✅ `WORK_ORDER_ASSIGNED`, `TICKET_RESOLVED`, `DISPUTE_DECIDED`, `TICKET_UPDATED` → "push sent (log)"; `dead-lettered` count in the worker log: **0** |

```text
13:46:40Z POST /api/identity/auth/login (mona, +201*******01) -> 200 role=MANAGER
13:46:40Z POST /api/identity/auth/login (omar, +201*******04) -> 200 role=WORKER
13:46:40Z POST /api/identity/auth/login (sara, +201*******09) -> 200 role=CITIZEN
13:46:40Z == T1: confirm 5/4 right after completion
13:46:41Z POST /api/civic/media/upload-urls INITIAL (sara) -> 200
13:46:41Z PUT <presigned INITIAL url, redacted> -> 200
13:46:41Z POST /api/civic/tickets (sara) -> 202 {'status': 'QUEUED'}
13:46:41Z GET /api/civic/receipts/{id} -> status=ACCEPTED ticket_id=e982cea1-ab45-4f65-aa62-40b3cae4f76c
13:46:41Z POST /api/civic/tickets/{id}/triage (mona) -> 200 status=TRIAGED
13:46:41Z POST /api/civic/tickets/{id}/assignments crew 1 (mona) -> 201 ticket_status=ASSIGNED
13:46:41Z POST /api/civic/work-orders/{id}/status START_TRAVEL (omar) -> 200 ticket_status=EN_ROUTE
13:46:41Z POST /api/civic/work-orders/{id}/status START_WORK (omar) -> 200 ticket_status=IN_PROGRESS
13:46:42Z POST /api/civic/media/upload-urls COMPLETION (omar) -> 200
13:46:42Z PUT <presigned COMPLETION url, redacted> -> 200
13:46:42Z POST /api/civic/work-orders/{id}/completion at the pin (omar) -> 200 ticket_status=RESOLVED
13:46:42Z POST /api/civic/tickets/{id}/confirmation 5/4 (sara) -> 201 status=CLOSED_VERIFIED source=REPORTER closed_at_set=True
13:46:42Z == T2: dispute with a presigned DISPUTE photo, then ACCEPT
… (report → triage → assign → START_TRAVEL → START_WORK → COMPLETION upload → completion: same as T1, all 2xx) …
13:46:43Z POST /api/civic/work-orders/{id}/completion at the pin (omar) -> 200 ticket_status=RESOLVED
13:46:43Z POST /api/civic/media/upload-urls DISPUTE (sara) -> 200
13:46:43Z PUT <presigned DISPUTE url, redacted> -> 200
13:46:43Z POST /api/civic/tickets/{id}/disputes (sara) -> 201 {'status': 'OPEN', keys: ['created_at', 'decided_at', 'decision_reason', 'id', 'reason', 'status', 'ticket_id', 'work_order_id']}
13:46:43Z POST /api/civic/tickets/{id}/disputes again (sara) -> 409 application/problem+json {"code": "DISPUTE_EXISTS", …}  (full body in §10)
13:46:43Z GET /api/civic/disputes (mona) -> 200 open_items=1 this=1
13:46:43Z   before  INITIAL    GET <presigned url, redacted> -> 200 image/jpeg 134 bytes
13:46:43Z   after   COMPLETION GET <presigned url, redacted> -> 200 image/jpeg 134 bytes
13:46:43Z   dispute DISPUTE    GET <presigned url, redacted> -> 200 image/jpeg 134 bytes
13:46:43Z   leaks in GET /disputes body: none
13:46:43Z POST /api/civic/disputes/{id}/decision ACCEPT (mona) -> 200 status=ACCEPTED
13:46:43Z GET /api/civic/tickets/{id} (mona) -> status=REOPENED resolved_at=None
13:46:43Z == T3: RESOLVED and left alone (CIVIC_AUTO_CLOSE_AFTER_S=120)
… (report → … → completion, all 2xx) …
13:46:44Z T3 = c8d58fb1-f1bc-49be-91fa-0f16290afe43 RESOLVED; waiting for CLOSED_AUTO
13:51:26Z GET /api/civic/tickets/{id} (mona) -> status=CLOSED_AUTO after 281 s; last history: RESOLVED -> CLOSED_AUTO actor_role=SYSTEM

$ docker compose logs worker | grep -E "TICKET_RESOLVED|WORK_ORDER_ASSIGNED"      (user ids are seed ids)
{"ts": "2026-12-10T13:46:43.012Z", … "msg": "push sent (log)", "template": "WORK_ORDER_ASSIGNED", "user_id": "7c1a…0004"}
{"ts": "2026-12-10T13:46:43.271Z", … "msg": "push sent (log)", "template": "TICKET_RESOLVED", "user_id": "7c1a…0009"}
{"ts": "2026-12-10T13:46:44.460Z", … "msg": "push sent (log)", "template": "WORK_ORDER_ASSIGNED", "user_id": "7c1a…0004"}
{"ts": "2026-12-10T13:46:44.712Z", … "msg": "push sent (log)", "template": "TICKET_RESOLVED", "user_id": "7c1a…0009"}
(+ "push handled … provider: log" for each; DISPUTE_DECIDED sent at 13:46:43, TICKET_UPDATED (CLOSED_AUTO) at 13:51:20.406Z)
$ docker compose logs worker | grep -c "dead-lettered"
0
```
Timing: the worker started at 13:46:20 and its start-up `auto_close` run found nothing (count 0; T3 did not exist yet). T3 became RESOLVED at 13:46:44. The next run at 13:51:20 (300 s interval) closed it, 276 s after RESOLVED; the polling script saw `CLOSED_AUTO` at 281 s, inside the expected 2–7 min. The worker was not restarted.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Pydantic range checks would answer `422` before `404`/`403` | FastAPI validates the body before the route runs | Range checks moved into the use case after the visibility/reporter checks; DTOs keep types only, limits documented with `json_schema_extra` |
| 2 | `GET /disputes` test found the reporter's id in the body | Photo keys are `uploads/{uploader sub}/{uuid}.jpg` (ADR-005), so the presigned URLs of the INITIAL and DISPUTE photos contain it, exactly as `GET /tickets/{id}` photos already do | Test strips photo URLs and then asserts no other field carries the id (§6 #1) |
| 3 | `test_worker_lifecycle` and `test_registry` failed after registering the timers | Both pinned the old timer list | Expectations updated (approved, §2) |
| 4 | Windows: Python edits wrote CRLF | `Path.write_text` translates newlines on Windows | Files normalised to LF before formatting/commit |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | Presigned photo URLs in `GET /disputes` contain the uploader's user id (key format, ADR-005) | Same as `GET /tickets/{id}` since P3-01; MANAGER-only endpoint | None for M3; an opaque key segment would need an ADR |
| 2 | Body *type* errors (`speed_rating: "five"`, unknown field, `decision: "MAYBE"`) still answer `422` before `404`/`403` | Only malformed requests; ranges follow §20.4 | None |
| 3 | `TICKET_RESOLVED` / `TICKET_UPDATED (CLOSED_AUTO)` texts say "72 hours" also when the demo uses `CIVIC_AUTO_CLOSE_AFTER_S=120` | Demo text only | None (demo setting) |
| 4 | Dispute history row has `reason = NULL` (the citizen's free text is kept in `disputes.reason` only); the decision row carries the manager's reason | Upvoters who can read the ticket history never see the reporter's dispute text | Confirm at wrap-up |
| 5 | `civic.auto_close` stops a run on a database error (the timer runner logs the class name); the rest are taken next run | At most one interval of delay | None |

## 7. Manual human steps needed
- None. (`.env.example` was already updated by the member, `f1553d2`.)

## 8. Contract & architecture checks
- [x] Endpoints, fields and codes are those of §20.4 / SAD Table 4.4 (`NOT_TICKET_REPORTER`, `TICKET_INVALID_TRANSITION` + `current_status`, `DISPUTE_EXISTS`, `DISPUTE_ALREADY_DECIDED`, shared `NOT_FOUND`, `MEDIA_KEY_NOT_OWNED`, `VALIDATION_FAILED`); audit actions `DISPUTE_ACCEPTED` / `DISPUTE_REJECTED` (§20.2)
- [x] `lint-imports`: 9 kept (worker imports only `civic.domain`, `civic.adapters`, `citypulse_common`, `worker.runtime`)
- [x] No PII: `DisputeOut`/`DisputeItem` never carry `raised_by`, `decided_by`, `reporter_id` or a phone; push params are template params only; timer logs carry counts, view names and `duration_ms`; refresh errors log the class name only
- [x] OpenAPI + web types regenerated and committed
- [x] No kernel file edited, no migration
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by `YoustinaM`

## 9. Proposed design changes
| Proposal | Reason | Affected docs |
|---|---|---|
| none | | |

## 10. Notes for the next task / reviewer (P5-04 citizen app, P5-05 web, P6-01 analytics)
Real responses (from the API test app; ids illustrative; presigned query strings redacted).

**`DisputeOut`** (`201` dispute, `200` decision):
```json
{
  "id": "8483deb1-13b7-40e0-a3f5-0517bc8312a4",
  "ticket_id": "7c3f4c6c-4432-4cf4-8acc-c1e4173dc9ea",
  "work_order_id": "7d7e2a41-0822-48a3-b71f-4e98889d3213",
  "status": "OPEN",
  "reason": "The hole is back after one day",
  "created_at": "2026-12-10T13:47:43.302867Z",
  "decided_at": null,
  "decision_reason": null
}
```
After a decision: `status` `ACCEPTED`/`REJECTED`, `decided_at` set, `decision_reason` = the manager's trimmed reason.

**`GET /disputes`** → `{items: [DisputeItem], next_cursor}`; one `DisputeItem`:
```json
{
  "id": "8483deb1-13b7-40e0-a3f5-0517bc8312a4",
  "ticket_id": "7c3f4c6c-4432-4cf4-8acc-c1e4173dc9ea",
  "work_order_id": "7d7e2a41-0822-48a3-b71f-4e98889d3213",
  "status": "OPEN",
  "reason": "The hole is back after one day",
  "created_at": "2026-12-10T13:47:43.302867Z",
  "decided_at": null,
  "decision_reason": null,
  "crew_id": 1,
  "ticket": {
    "id": "7c3f4c6c-4432-4cf4-8acc-c1e4173dc9ea",
    "category_id": 1,
    "status": "DISPUTED_ESCALATED",
    "severity": "MEDIUM",
    "location": { "lat": 30.0444, "lng": 31.2357 },
    "landmark_text": null,
    "zone_id": null,
    "upvote_count": 0
  },
  "photos": {
    "before": [
      {
        "id": "6adaaec5-b933-48d0-b171-8a69ed3a7d77",
        "media_type": "INITIAL",
        "url": "http://localhost:9000/media/civic-media/uploads/4ee99f50-…/ec4be0e4-….jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&…&X-Amz-Signature=<redacted>",
        "expires_at": "2026-12-10T14:02:43Z",
        "captured_at": null,
        "created_at": "2026-12-10T13:47:43.027646Z"
      }
    ],
    "after": [
      {
        "id": "3301e274-572f-4b32-9d53-7ec50ecabd5a",
        "media_type": "COMPLETION",
        "url": "http://localhost:9000/media/civic-media/uploads/7c1a0000-…-000000000004/53fb46ff-….jpg?…&X-Amz-Signature=<redacted>",
        "expires_at": "2026-12-10T14:02:43Z",
        "captured_at": "2026-12-10T13:47:33.217850Z",
        "created_at": "2026-12-10T13:47:43.229454Z"
      }
    ],
    "dispute": {
      "id": "10cc9049-d084-40e1-a07d-1ee7ae9ee6db",
      "media_type": "DISPUTE",
      "url": "http://localhost:9000/media/civic-media/uploads/4ee99f50-…/1a265f00-….jpg?…&X-Amz-Signature=<redacted>",
      "expires_at": "2026-12-10T14:02:43Z",
      "captured_at": null,
      "created_at": "2026-12-10T13:47:43.302867Z"
    }
  }
}
```
Query: `status` = `OPEN` (default) | `ACCEPTED` | `REJECTED`; `limit` 1–100 (default 20); `cursor` = `next_cursor` (bad → `422`, field `cursor`). Newest first by `created_at`. The P5-05 badge can poll `GET /disputes?status=OPEN&limit=100`.

**`DISPUTE_EXISTS`** (live, second dispute on T2):
```json
{
  "type": "https://citypulse.local/problems/dispute-exists",
  "title": "A dispute already exists",
  "status": 409,
  "detail": "This repair has already been disputed.",
  "instance": "/api/civic/tickets/6d9cf040-4325-49ec-a7d7-ed60d907f0f6/disputes",
  "code": "DISPUTE_EXISTS",
  "trace_id": "<trace id>",
  "retryable": false
}
```
**`NOT_TICKET_REPORTER`** (real handler output; an upvoter confirming or disputing):
```json
{
  "type": "https://citypulse.local/problems/not-ticket-reporter",
  "title": "Only the reporter can do this",
  "status": 403,
  "detail": "Only the reporter can do this.",
  "instance": "/api/civic/tickets/6d9cf040-4325-49ec-a7d7-ed60d907f0f6/confirmation",
  "code": "NOT_TICKET_REPORTER",
  "trace_id": "<trace id>",
  "retryable": false
}
```
Validation failures carry `errors[0].field` = `speed_rating` | `quality_rating` | `comment` | `reason` | `media_key` (code `VALIDATION_FAILED`). `TICKET_INVALID_TRANSITION` carries `current_status` (P5-01 §10). A citizen who cannot see the ticket gets `404 TICKET_NOT_FOUND`, never `403`.

**Requests:** confirmation `{speed_rating: 1–5, quality_rating: 1–5, comment?}` → `201` citizen ticket detail (`source: "REPORTER"`, `status: "CLOSED_VERIFIED"`). Dispute `{reason, media_key}` — upload first with `POST /media/upload-urls {media_type: "DISPUTE", count: 1, ticket_id}` (no auth header on the `PUT`). Decision `{decision: "ACCEPT" | "REJECT", reason}`.

**Pushes:** confirm → `TICKET_UPDATED {status: CLOSED_VERIFIED}` to upvoters; dispute → none; decision → `DISPUTE_DECIDED {decision: ACCEPTED|REJECTED}` to the reporter + `TICKET_UPDATED {status: REOPENED|CLOSED_BY_MANAGER}` to upvoters; auto-close → `TICKET_UPDATED {status: CLOSED_AUTO}` to every subscriber.

**Timer settings (worker, §20.8):**
| Env var | Default | Demo |
|---|---|---|
| `CIVIC_AUTO_CLOSE_INTERVAL_S` | `300` | `300` |
| `CIVIC_AUTO_CLOSE_AFTER_S` | `259200` (72 h) | **`120`** |
| `CIVIC_MV_REFRESH_INTERVAL_S` | `300` | `300` |

A number > 0 (else the worker refuses to start); empty = default. Both timers run once at start. With the demo value a ticket closes 2–7 min after RESOLVED (120 s age + up to one 300 s interval). Run them with `CIVIC_AUTO_CLOSE_AFTER_S=120 docker compose up -d --build` (compose passes `${CIVIC_AUTO_CLOSE_AFTER_S:-259200}`).

**P6-01:** `mv_defect_heatmap` / `mv_response_times` are refreshed `CONCURRENTLY` every 5 min by `civic_svc` (the owner); a fresh deploy has them refreshed at worker start.
