# P5-01 — Completion Report

| Field | Value |
|---|---|
| Task | P5-01 — Civic Workflow: kernel (Part A) · API (Part B) |
| Member | Zeyad Mohamed (`zeyadx911`) |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | Part A: `feat/P5-01-civic-workflow-kernel` (merged as `eeb9f9b`, #52) · Part B: `feat/P5-01-civic-workflow-api` |
| PR | Part A: https://github.com/Moaz-Waell/CityPulse/pull/52 · Part B: https://github.com/Moaz-Waell/CityPulse/pull/53 |
| Rebased on `origin/dev` at | Part A: `7d7fd9c` · Part B: `eeb9f9b` (#52 merge) |
| Overall status | Part A ✅ Complete · Part B ✅ Complete (worker rendering of the Phase 5 pushes pending P5-02, Part B §4b) |

---

# Part A — Workflow kernel

## 1. Summary
- `civic.domain.ticket_state_machine`: `Action` (11), one transition table that copies §20.2 (from states, to state, roles, `sets_resolved_at` / `sets_closed_at` / `clears_resolved_at`), `plan()`, `InvalidTransition` (→ `409 TICKET_INVALID_TRANSITION` + `current_status`), `FINAL_STATUSES`, role `SYSTEM`.
- `civic.domain.workflow`: `Actor`, `LockedTicket`, `Subscriber`, the ports `TicketTx` and `UnitOfWork[TxT]`, and `PushOutbox`. `PushOutbox.flush` publishes after `COMMIT` and never raises on a publish error.
- `civic.domain.notifications`: the 6 Phase 5 template names (in `WORKFLOW_TEMPLATES`, see §6 #3), `work_order_link()`, `OutgoingPush`, `pushes_for_move()` (the §20.6 recipient table) and `work_order_pushes()` (assign / reassign). The `REPORT_*` code is unchanged.
- `civic.domain.access` adds `ConflictError` (409) with extension members, `InvalidInputError(…, extensions=)` and the Phase 5 code constants. `civic.api.deps` maps `ConflictError` to 409, passes the extensions on as problem members, and adds titles for the new codes.
- `civic.adapters.workflow_repository`: `SqlTicketTx` (`lock` FOR UPDATE, guarded `move` + history row, `subscribers`, `audit`) and `SqlUnitOfWork(engine, tx_factory=SqlTicketTx)`, which opens one connection per transaction at READ COMMITTED.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/domain/ticket_state_machine.py` | created | R1 |
| `backend/packages/civic/src/civic/domain/workflow.py` | created | R2 ports, `Actor`, `LockedTicket`, `Subscriber`, `PushOutbox` |
| `backend/packages/civic/src/civic/domain/notifications.py` | edited (appended) | R3 Phase 5 names in `WORKFLOW_TEMPLATES` + `ALL_TEMPLATES` (`TEMPLATES` unchanged), deep links, `OutgoingPush`, `pushes_for_move`, `work_order_pushes` |
| `backend/packages/civic/src/civic/domain/access.py` | edited | R4 `ConflictError`, `CivicError.extensions`, `InvalidInputError(extensions=)`, 8 code constants |
| `backend/packages/civic/src/civic/api/deps.py` | edited | R4 `ConflictError` → 409, `**exc.extensions` passed to `problem_response`, 8 titles |
| `backend/packages/civic/src/civic/adapters/workflow_repository.py` | created | R5 `SqlTicketTx`, `SqlUnitOfWork` |
| `backend/packages/civic/tests/test_ticket_state_machine.py` | created | 132 (action × state) pairs, 55 role pairs, role-before-state, `FINAL_STATUSES`, problem+json mapping (409 `current_status`, 422 `distance_m`) |
| `backend/packages/civic/tests/test_workflow.py` | created | `PushOutbox` (failing notifier, cancellation, flush after commit, rollback never flushes) |
| `backend/packages/civic/tests/test_notifications.py` | created (did not exist) | one test per §20.6 row, actor exclusion, `dedupe_key` format, work-order pushes |
| `backend/packages/civic/tests/test_workflow_repository.py` | created | PostGIS testcontainer, logged in as `civic_svc` |
| `docs/m3/reports/P5-01_REPORT.md` | created | this report |

### Out-of-scope edits
| Path | Why it was necessary |
|---|---|
| none | — |

## 3. Acceptance Criteria check (Part A)
| AC | Status | Evidence |
|---|---|---|
| AC1 state-machine table covers 12 × 11 pairs | ✅ | `test_every_action_state_pair` (132 parametrised cases) + `test_table_covers_every_action_and_all_12_states` |
| AC1 `SqlTicketTx` concurrency: one winner | ✅ | `test_two_concurrent_moves_exactly_one_wins` (lock → plan → move, `asyncio.gather`, two connections) and `test_guarded_update_alone_serialises_a_racing_move` (stale read without a lock: blocked on A's row lock, then 0 rows → `InvalidTransition(TRIAGED)`, one history row) |
| AC1 `PushOutbox.flush` never raises | ✅ | `test_flush_never_raises_and_logs_without_pii` (failing notifier; the other pushes still go out), `test_flush_lets_cancellation_propagate` |
| AC4 static + no revision | ✅ | ruff / format / mypy / lint-imports "9 kept"; `alembic heads` = `0001_civic_initial (head)` (unchanged) |
| AC6 generated files current | ✅ | OpenAPI export + `gen:api`: no diff (Part A adds no routes) |
| AC2, AC3, AC5 | Part B | — |
| AC7 PR CI | ✅ | PR #52: backend, agent-docs, protected-docs, no-ai-attribution all pass (§4) |

### Your plan adjustments, one by one
1. **Role is checked before state.** This is my reading of the spec: §20.2 does not order the two checks, and §20.3 puts identity/relation checks before state checks. `plan()` raises `ForbiddenError(AUTH_ROLE_FORBIDDEN)` for a wrong role in any state. Pinned by `test_role_is_checked_before_state`.
2. **`FINAL_STATUSES`** = `{CLOSED_VERIFIED, CLOSED_BY_MANAGER, CLOSED_AUTO, REJECTED}`, listed explicitly. `civic.ticket_status` (migration 0001) has 12 values, and these 4 are the only ones no action leaves (`test_final_statuses_are_left_by_no_action`). There is no other terminal state.
3. `test_notifications.py` did not exist, so it was created. The `REPORT_*` tests in `test_dedup_rules.py` are untouched and pass.
4. **SYSTEM / NULL actor.** In migration 0001, `ticket_status_history.actor_role` is `String(20)` with no CHECK and `actor_id` is nullable, and `audit_log.actor_id` is nullable. `test_system_move_has_null_actor` proves it on PostGIS: history row `(RESOLVED, CLOSED_AUTO, NULL, 'SYSTEM', NULL)` and an audit row with `actor_id NULL`. No migration was needed.
5. **No severity in the kernel.** Part B's `SqlAssignmentTx(SqlTicketTx)` (in `work_order_repository.py`) will add `set_severity(ticket_id, severity)` for triage, in the same transaction as the move. The kernel files are frozen after this PR.
6. **`PushOutbox.flush` catches `Exception`**, not `BaseException`, so `CancelledError` propagates (`test_flush_lets_cancellation_propagate`). Pattern tests: `test_pattern_pushes_collected_in_the_block_flushed_after_commit` and `test_pattern_rollback_never_reaches_flush`.
7. **`pushes_for_move`, one test per §20.6 row:**
   - `test_resolved_tells_the_reporter_to_confirm_and_upvoters_the_status`
   - `test_rejected_goes_to_every_subscriber`
   - `test_updated_goes_to_upvoters_only[CLOSED_VERIFIED|REOPENED|CLOSED_BY_MANAGER]`
   - `test_dispute_decision_adds_dispute_decided_for_the_reporter[REOPENED-ACCEPTED|CLOSED_BY_MANAGER-REJECTED]`
   - `test_closed_auto_goes_to_every_subscriber`
   - `test_silent_moves_send_nothing[TRIAGED|ASSIGNED|EN_ROUTE|IN_PROGRESS|…]`
   - `test_actor_never_gets_a_push[…]`
   - `test_ticket_dedupe_key_format`
   - `test_assign_pushes_to_every_new_crew_member`
   - `test_reassign_cancels_for_the_old_crew_and_assigns_the_new_one`
8. §10 below is written for P5-02.
9. **Branch base:** `feat/P5-01-civic-workflow-kernel` was created from `origin/dev` = `7d7fd9c` (the P5-kickoff merge, #50). `git merge-base --is-ancestor origin/dev HEAD` succeeds.

## 4. Verification commands — real results
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
322 files already formatted
Success: no issues found in 303 source files
Contracts: 9 kept, 0 broken.

$ uv run pytest packages/civic/tests -q
513 passed in 112.30s            (PostGIS + Redis testcontainers, Docker Desktop 29.10.1)

$ uv run pytest packages -q      (full, no -k filter; after the WORKFLOW_TEMPLATES fix)
1730 passed, 1 skipped in 234.49s

$ uv run pytest packages/civic/tests/test_workflow_repository.py -q
14 passed in 13.60s

$ uv run pytest tests/integration/test_civic_workflow.py tests/integration/test_civic_intake.py -q
test_civic_workflow.py: Part B deliverable (R12), does not exist yet, not applicable to Part A.
test_civic_intake.py: 11 passed in 21.69s

$ uv run pytest packages/worker/tests -q -k "intake or notify"      (extra: consumers of notifications.py)
128 passed, 1 skipped, 176 deselected

$ (alembic heads, per package)
identity: 0001_identity_initial (head) · civic: 0001_civic_initial (head) · emergency: 0001_emergency_initial (head)

$ make openapi && git diff --stat docs/api
`make` is not installed in Git Bash on this laptop, so I ran the recipe directly:
cd backend && uv run python scripts/export_openapi.py → wrote openapi-{identity,civic,emergency}.json
git diff --stat docs/api → (empty)

$ cd frontend/web && npm ci && npm run gen:api && git diff --stat src/shared/api/generated && npm run typecheck
gen:api wrote openapi-{civic,emergency,identity}.ts → git diff --stat: (empty) · tsc -b --noEmit: no errors

$ docker compose up -d --build && SMOKE_STRICT=1 bash infra/scripts/smoke.sh
First run right after `up`: identity/emergency answered 503 while their containers were still starting → FAILED.
After every service reported healthy (`docker compose ps`), I reran it: exit 0
GET /healthz -> 200 · /api/{identity,civic,emergency}/openapi.json -> 200 · jwks -> 200
web console 200 · /api/nope -> 404 · worker started · smoke: done
```
**PR CI** (https://github.com/Moaz-Waell/CityPulse/pull/52, after `b5d6a42`):

| Check | Result |
|---|---|
| backend | ✅ pass (3m52s) |
| agent-docs | ✅ pass |
| protected-docs | ✅ pass |
| no-ai-attribution | ✅ pass |

`web` and `mobile` did not run (no files under `frontend/` changed). The first push (`2543105`) had `backend` ❌ (`test_names_match_civic_domain`), fixed by `b5d6a42` (§5 #6).

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | PostGIS tests skipped on the first run | Docker Desktop was not running | Started Docker Desktop and reran: 14 passed |
| 2 | Edits made with a Python script left CRLF line endings | `Path.write_text` on Windows | Converted to LF before committing |
| 3 | ruff `N818` on `InvalidTransition` | The name has no `Error` suffix, but §20.1 fixes it | `# noqa: N818` with the reason |
| 4 | Import cycle risk: `workflow` ↔ `notifications` | `PushOutbox` needs the push type; `pushes_for_move` needs subscribers | `OutgoingPush` lives in `notifications.py` (re-exported by `workflow`); `pushes_for_move` takes a structural `Recipient` protocol |
| 6 | PR #52 `backend` check failed: `test_names_match_civic_domain` (1 failed, 1728 passed) | Phase 5 names were added to `TEMPLATES`, which the worker test requires to have texts; locally I had run the worker tests only with `-k "intake or notify"`, which skipped that test | Names moved to `WORKFLOW_TEMPLATES` (§6 #3); the full `uv run pytest packages -q` now runs before every push |
| 7 | One full local run failed `test_api_intake.py::test_redis_down_second_intake_is_fast_and_leaves_no_future` (second 503 took more than 100 ms) | Timing assertion under load: the compose stack was running at the same time; the file is not touched by P5-01 | It passed 3 times in isolation (52/52) and the full rerun passed (1730 passed, 1 skipped) |
| 5 | First strict smoke run reported FAILED | Ran before the rebuilt services were healthy | Waited for healthy and reran: exit 0 |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `pushes_for_move(…, decision=…)` raises `ValueError` unless the decision matches the target status (`ACCEPTED`↔REOPENED, `REJECTED`↔CLOSED_BY_MANAGER) | This guards against a P5-02 wiring mistake; it is not in §20.6, which only says the decision is `ACCEPTED`/`REJECTED` | P5-02: pass `decision` only from `POST /disputes/{id}/decision` |
| 3 | **Deviation from R3:** the 6 Phase 5 names are in a separate `WORKFLOW_TEMPLATES` set (`ALL_TEMPLATES = TEMPLATES \| WORKFLOW_TEMPLATES`), and `TEMPLATES` stays the 3 `REPORT_*` names exactly as on `origin/dev`. Approved by Zeyad (option A) | The P3-02 test `worker/tests/civic/test_civic_templates.py::test_names_match_civic_domain` asserts `set(PUSH_TEMPLATES) >= notifications.TEMPLATES`, so it requires a worker text for every name in `TEMPLATES`. Those texts belong to P5-02 (`templates.py`), so CI went red on PR #52. No civic code checks a template name against `TEMPLATES` (checked with grep) | P5-02, see §10 |
| 2 | `work_order_pushes` uses `"{template}:{work_order_id}:{user_id}"` for both assign and reassign | §20.6 names this format for reassign and says nothing explicit about the first assign; with the work-order id, reassigning back to a crew still sends a push | Confirm at wrap-up |

## 7. Manual human steps needed
- None for Part A.

## 8. Contract & architecture checks
- [x] No endpoint, field, state or error code invented. The codes come from Table 4.4 / §20.3; the template names from §20.6.
- [x] `uv run lint-imports`: 9 kept (the domain imports no SQLAlchemy/Redis; the adapter imports domain only)
- [x] No secrets or PII. `audit` details are caller-supplied JSON; the kernel itself writes no phone, name or token. The `push not queued` log carries the template and ticket id only (tested).
- [x] OpenAPI unchanged (no route changes in Part A; the export shows no diff)
- [x] No AI attribution in commits
- [x] Commits authored by `zeyadx911`

## 9. Proposed design changes
| Proposal | Reason | Affected docs |
|---|---|---|
| none | | |

## 10. Notes for the next task / reviewer (P5-02 Youstina, P5-01 Part B, P5-03/P5-05)

**P5-02, push texts (required):** add the `en` + `ar` texts for `WORK_ORDER_ASSIGNED`, `WORK_ORDER_CANCELLED`, `TICKET_RESOLVED`, `TICKET_REJECTED`, `TICKET_UPDATED` and `DISPUTE_DECIDED` (params as §20.6) to `PUSH_TEMPLATES` in `worker/identity/notify/templates.py`, and change `test_names_match_civic_domain` to `assert set(PUSH_TEMPLATES) >= notifications.ALL_TEMPLATES`. `pushes_for_move` / `work_order_pushes` only ever produce names in `WORKFLOW_TEMPLATES` (`test_every_built_push_uses_a_workflow_template`).

**Kernel files are frozen after this PR:** `ticket_state_machine.py`, `workflow.py`, `workflow_repository.py` and the Phase 5 part of `notifications.py`. Extend them by subclassing in your own files (§20.1).

**Subclass `SqlTicketTx` + wire it** (pattern from `test_subclass_is_wired_through_the_tx_factory`):
```python
# civic/domain/feedback_service.py — the port for your extra statements
class FeedbackTx(TicketTx, Protocol):
    async def resolving_work_order(self, ticket_id: UUID) -> UUID | None: ...

# civic/adapters/feedback_repository.py
from civic.adapters.workflow_repository import SqlTicketTx

class SqlFeedbackTx(SqlTicketTx):
    async def resolving_work_order(self, ticket_id: UUID) -> UUID | None:
        row = (await self.conn.execute(text(
            "SELECT id FROM civic.work_orders WHERE ticket_id = :t AND status = 'COMPLETED'"
            " ORDER BY completed_at DESC LIMIT 1"), {"t": ticket_id})).first()
        return None if row is None else row.id

# civic/main.py (API) or the worker module (timer)
uow: UnitOfWork[SqlFeedbackTx] = SqlUnitOfWork(engine, SqlFeedbackTx)   # default: SqlTicketTx
```
`self.conn` is the transaction's `AsyncConnection`. Never write `civic.tickets.status` yourself: call `tx.move(ticket, plan(...), actor, reason)`.

**Use-case pattern with `PushOutbox`:**
```python
outbox = PushOutbox()
async with uow.begin() as tx:                       # READ COMMITTED, one connection
    ticket = await tx.lock(ticket_id)               # SELECT … FOR UPDATE
    if ticket is None:
        raise NotFoundError(TICKET_NOT_FOUND, "…")
    transition = plan(Action.CONFIRM, ticket.status, caller.role)   # 403 / 409
    moved = await tx.move(ticket, transition, Actor(caller.sub, caller.role), None)
    # … your own statements (ratings row, dispute row) on the same tx …
    outbox.add(*pushes_for_move(ticket.id, moved.status, await tx.subscribers(ticket.id),
                                caller.sub))
# COMMIT happened here. An exception above rolled back and flush is never reached.
await outbox.flush(notifier)    # CivicNotifier (RedisCivicNotifier); logs "push not queued", never raises
```
Timer (`AUTO_CLOSE`): `Actor(None, SYSTEM)` with `SYSTEM` from `civic.domain.ticket_state_machine`; history gets `actor_id NULL, actor_role 'SYSTEM'`. A ticket confirmed meanwhile makes `move` raise `InvalidTransition`; catch it and skip that ticket. Dispute decision: `pushes_for_move(..., decision="ACCEPTED"|"REJECTED")` adds `DISPUTE_DECIDED` for the reporter.

**Errors:** `raise ConflictError(DISPUTE_EXISTS, "…")` → 409; extension members as kwargs (`ConflictError(code, detail, current_status="…")`); `InvalidInputError(field, detail, code=…, extensions={"distance_m": 63.4})` → 422 with `errors[0].field` and the extension member.

**`TICKET_INVALID_TRANSITION` body (real handler output, trace id redacted):**
```json
{
  "type": "https://citypulse.local/problems/ticket-invalid-transition",
  "title": "Not possible in the ticket's current status",
  "status": 409,
  "detail": "This action is not possible while the ticket is RESOLVED.",
  "instance": "/api/civic/work-orders/7b1c0000-0000-4000-8000-000000000000/status",
  "code": "TICKET_INVALID_TRANSITION",
  "trace_id": "<trace id>",
  "retryable": false,
  "current_status": "RESOLVED"
}
```
`OUTSIDE_GEOFENCE` (422, `distance_m`) and the exact `WorkOrderOut` / `WorkOrderItem` JSON will be added in the Part B section.

---

# Part B — Workflow API

## B1. Summary
- **Triage / reject** (`POST /tickets/{id}/triage`, `/reject`, DISPATCHER + MANAGER) go through the kernel: lock → `plan` → `move`. Triage also runs `set_severity` in the same transaction, and both write an audit row. Reject pushes `TICKET_REJECTED` to every subscriber after commit. Both answer with the staff ticket detail.
- **Assign / reassign** (`POST /tickets/{id}/assignments` → `201 WorkOrderOut`) follow §20.3 in order:
  1. `CREW_INACTIVE`
  2. `404 TICKET_NOT_FOUND`
  3. assign from SUBMITTED / TRIAGED / REOPENED
  4. reassign from ASSIGNED to another crew: old work order `CANCELLED` **before** the new `ACTIVE` INSERT, no history row, audit `TICKET_REASSIGNED {from_crew_id, to_crew_id}`
  5. `409 ACTIVE_WORK_ORDER_EXISTS` for the same crew or EN_ROUTE / IN_PROGRESS
  6. `409 TICKET_INVALID_TRANSITION` otherwise

  A unique violation on `uq_work_orders_ticket_id_active` becomes `409 ACTIVE_WORK_ORDER_EXISTS`. Pushes: `WORK_ORDER_ASSIGNED` to the new crew and, on reassign, `WORK_ORDER_CANCELLED` to the old crew. The `dedupe_key` carries the work-order id for both first assignment and reassign.
- **Crew endpoints** (WORKER):
  - `GET /work-orders/mine`: by `ST_Distance` with a position, else by `assigned_at`; `LIMIT 100`; WGS84 ranges only, no Egypt box.
  - `POST /work-orders/{id}/status`: START_TRAVEL / START_WORK.
  - `POST /work-orders/{id}/completion` (FR-10): 50 m geofence computed in PostGIS (unrounded comparison, rounded answer); 10-minute photo age; 60 s future skew; `COMPLETION` media row; work order `COMPLETED`; `move(COMPLETE)`; pushes after commit.
- **Lock order everywhere:** the ticket `FOR UPDATE` first, then the work order `FOR UPDATE`. Crew actions read the work order unlocked for the crew check (`403 NOT_ASSIGNED_CREW`, also for an unknown id), then lock the ticket and re-read the work order `FOR UPDATE`.
- **`GET /tickets/{id}`** gains `work_order` {id, crew_id, status, assigned_at, completed_at} (R10b). **`GET /crews`** (MANAGER, `Admin & Analytics`) is read-only.
- The kernel is extended only by subclassing: `SqlAssignmentTx(SqlTicketTx)` (+ `set_severity`), wired with `SqlUnitOfWork(db, SqlAssignmentTx)`. No kernel file was edited, and no migration was added.

## B2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/domain/work_orders.py` | created | read models, `AssignmentTx(TicketTx, Protocol)`, `WorkOrderReader`, `CrewReader`, `WorkOrderService` (mine / status / completion), `GEOFENCE_M`, `PHOTO_MAX_AGE_S` |
| `backend/packages/civic/src/civic/domain/assignment_service.py` | created | `AssignmentService` (triage / reject / assign / reassign) |
| `backend/packages/civic/src/civic/adapters/work_order_repository.py` | created | `SqlAssignmentTx(SqlTicketTx)`, `SqlWorkOrderQueries` |
| `backend/packages/civic/src/civic/api/workflow.py` | edited | 6 routes added; `GET /tickets` unchanged |
| `backend/packages/civic/src/civic/api/crews.py`, `api/schemas/crews.py` | created | `GET /crews`, `CrewOut` |
| `backend/packages/civic/src/civic/api/schemas/workflow.py` | edited | `TriageIn`, `RejectIn`, `AssignmentIn`, `StatusActionIn`, `CompletionIn` (+ `CaptureLocationIn`), `WorkOrderOut`, `WorkOrderItem`, `WorkOrderPage` |
| `backend/packages/civic/src/civic/main.py`, `api/deps.py` | edited | only the P5-01 wiring and dependency lines (3 services, 1 router) |
| `backend/packages/civic/tests/test_assignment_service.py`, `test_work_orders.py` | created | unit tests with fakes, one per §20.3 branch |
| `backend/packages/civic/tests/test_work_order_repository.py` | created | PostGIS: 49/51 m geodesic, partial unique index, cancel-then-insert, duplicate key, `mine` ordering, same-crew race |
| `backend/packages/civic/tests/test_api_workflow.py`, `test_api_crews.py` | created | 401/403 guards, problem shapes, response shapes, OpenAPI |
| `backend/packages/civic/tests/test_api_reads.py` | edited | R10b `work_order` assertions + 1 test |
| `backend/tests/integration/test_civic_workflow.py` | created | R12 |
| `docs/api/openapi-civic.json`, `frontend/web/src/shared/api/generated/openapi-civic.ts` | regenerated | export recipe + `npm run gen:api` |

### Edits R10b needs and other implied files (approved)
| Path | Why it was necessary |
|---|---|
| `backend/packages/civic/src/civic/domain/ticket_reads.py` | R10b: `WorkOrderRef`, `TicketDetail.work_order`, `TicketReader.current_work_order` |
| `backend/packages/civic/src/civic/adapters/ticket_queries.py` | R10b: `CURRENT_WORK_ORDER_SQL` (ACTIVE first, else latest `assigned_at`; never `assigned_by`) |
| `backend/packages/civic/src/civic/api/schemas/intake.py` | R10b: `TicketWorkOrderOut`, `TicketDetailOut.work_order` |
| `backend/tests/support/civic_workflow_fakes.py` | Not in §3.1. In-memory fakes shared by the two unit-test modules. pytest runs with `--import-mode=importlib`, which cannot import a sibling test module, and shared test helpers already live in `tests/support/` (`emergency_harness.py`) |

## B3. Acceptance Criteria check (Part B)
| AC | Status | Evidence |
|---|---|---|
| AC2 exact §20.3 codes in order, one test per branch | ✅ | `test_assignment_service.py`, `test_work_orders.py` (`test_c1`…`test_c8`: each request would also fail every later check), `test_api_workflow.py::test_completion_error_order`, `test_assign_errors_in_order` |
| AC2 OpenAPI summaries, tags, problem responses | ✅ | `test_openapi_documents_the_workflow_routes` (tag `Workflow`), `test_api_crews.py::test_openapi_tag` (`Admin & Analytics`) |
| AC3 R12 integration | ✅ | `tests/integration/test_civic_workflow.py`: 2 passed. 51 m → `OUTSIDE_GEOFENCE` (`distance_m ≈ 51.0`), 11-min photo → `PHOTO_TOO_OLD`, 49 m → RESOLVED, 6 history rows (no reassign row), 7 `notify.outbound` entries in order, nothing queued by the failed attempts, parallel same-crew assignment → one 201 + one 409 |
| AC4 static, no revision | ✅ | ruff / format / mypy / lint-imports "9 kept"; no file under `migrations/` changed |
| AC5 live | ✅ | B4b: the full flow through the gateway; pushes on `notify.outbound` (worker rendering pending P5-02) |
| AC6 generated files | ✅ | regenerated after the rebase (`dev` had not moved past `eeb9f9b`); a second export + `gen:api` → `git diff --exit-code` empty |
| AC7 PR CI | ✅ | #53: every check green (B4c) |

## B4. Verification commands — real results
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed! · 334 files already formatted · Success: no issues found in 313 source files · Contracts: 9 kept, 0 broken

$ uv run pytest packages/civic/tests -q   (P5-01 files)
test_assignment_service + test_work_orders: 62 passed · test_work_order_repository: 10 passed
test_api_workflow + test_api_crews + test_api_reads: 55 passed

$ uv run pytest tests/integration/test_civic_workflow.py tests/integration/test_civic_intake.py -q
13 passed                  (also in reverse order: 13 passed; whole folder `-m integration`: 73 passed)

$ uv run pytest packages -q   (full, no -k)
1 failed, 1838 passed, 1 skipped. The failure is test_category_fallback.py::test_fifty_timed_out_reads_leak_no_connection (P3-06), see B6 #1

$ make openapi && git diff --stat docs/api        (recipe run directly: `make` is not installed in Git Bash)
docs/api/openapi-civic.json | 1065 +++-  (committed; a rerun gives no diff)

$ cd frontend/web && npm ci && npm run gen:api && git diff --stat src/shared/api/generated && npm run typecheck
openapi-civic.ts | 780 +++  (committed; a rerun gives no diff) · typecheck OK
also: npm run lint && npm test -- --run && npm run build → 35 files / 464 tests passed, built

$ docker compose up -d --build && SMOKE_STRICT=1 bash infra/scripts/smoke.sh
exit 0 · gateway/identity/civic/emergency 200 · smoke: done
(gateway serves /api/civic/{crews, tickets/{id}/triage, tickets/{id}/assignments, work-orders/mine, work-orders/{id}/status, work-orders/{id}/completion}; unauthenticated /work-orders/mine → 401 application/problem+json)
```

### B4b. Live check (AC5)
Run by Zeyad's agent on 2026-12-09 against `docker compose up -d --build` (branch `ef9a8c7`), all requests through the gateway `http://localhost:8080`. Logins use the local seed password (compose default). Tokens and presigned URLs were never printed, and phone numbers are masked. The photos are a generated 1×1 JPEG.
```text
POST /api/identity/auth/login (Mona, +201*******01) -> 200 role=MANAGER
POST /api/identity/auth/login (Omar, +201*******04) -> 200 role=WORKER
POST /api/identity/auth/login (Sara, +201*******09) -> 200 role=CITIZEN
POST /api/civic/media/upload-urls INITIAL (Sara) -> 200
PUT <presigned INITIAL url, redacted> -> 200
POST /api/civic/tickets (Sara) -> 202 {'status': 'QUEUED'}
GET /api/civic/receipts/{id} -> status=ACCEPTED ticket_id=6de95fa1-fc6c-4c45-bb35-6c6dc626604b
POST /api/civic/tickets/{id}/triage (Mona) -> 200 {'status': 'TRIAGED', 'severity': 'HIGH'}
POST /api/civic/tickets/{id}/assignments crew 1 (Mona) -> 201 {'status': 'ACTIVE', 'ticket_status': 'ASSIGNED', 'crew_id': 1}
GET /api/civic/work-orders/mine?lat=30.0450&lng=31.2360 (Omar) -> 200 items=1 this=[('ASSIGNED', 562.9)]
POST /api/civic/work-orders/{id}/status START_TRAVEL (Omar) -> 200 {'status': 'ACTIVE', 'ticket_status': 'EN_ROUTE'}
POST /api/civic/work-orders/{id}/status START_WORK (Omar) -> 200 {'status': 'ACTIVE', 'ticket_status': 'IN_PROGRESS'}
POST /api/civic/media/upload-urls COMPLETION (Omar) -> 200
PUT <presigned COMPLETION url, redacted> -> 200
POST /api/civic/work-orders/{id}/completion at the pin (Omar) -> 200 {'status': 'COMPLETED', 'ticket_status': 'RESOLVED', 'completed_at': '2026-12-09T01:24:03.995053Z'}
GET /api/civic/tickets/{id} (Sara) -> status=RESOLVED work_order={'crew_id': 1, 'status': 'COMPLETED'}
   history=[(None,'SUBMITTED','CITIZEN'), ('SUBMITTED','TRIAGED','MANAGER'), ('TRIAGED','ASSIGNED','MANAGER'),
            ('ASSIGNED','EN_ROUTE','WORKER'), ('EN_ROUTE','IN_PROGRESS','WORKER'), ('IN_PROGRESS','RESOLVED','WORKER')]
   photos=['INITIAL', 'COMPLETION']

$ docker compose exec redis redis-cli XRANGE notify.outbound - +   (this ticket's entries; template, recipient, param names)
1796779442935-0 notify.push REPORT_ACCEPTED     to 7c1a…0009 (Sara) params [ticket_id, ticket_ref]
1796779443618-0 notify.push WORK_ORDER_ASSIGNED to 7c1a…0004 (Omar) params [ticket_ref, work_order_id]  dedupe WORK_ORDER_ASSIGNED:be6d0542-…:7c1a…0004
1796779444030-0 notify.push TICKET_RESOLVED     to 7c1a…0009 (Sara) params [ticket_id, ticket_ref]     dedupe TICKET_RESOLVED:6de95fa1-…:RESOLVED:7c1a…0009
```
The first report merged into an older ticket within 30 m (a P3 rule), so the script reported again at another random point. Only the accepted attempt is shown.

**Worker rendering pending P5-02.** The worker sent `REPORT_ACCEPTED` ("push sent (log)"). `WORK_ORDER_ASSIGNED` and `TICKET_RESOLVED` were dead-lettered ("entry dead-lettered", `notify.outbound`) because their texts arrive with P5-02 (`worker/identity/notify/templates.py`). Once P5-02 is merged, a rerun should show "push sent (log)" for both.

### B4c. PR CI (#53, https://github.com/Moaz-Waell/CityPulse/pull/53, head `d33aec2`)
| Check | Result | Time |
|---|---|---|
| backend | ✅ pass | 4m35s |
| web | ✅ pass | 1m13s |
| agent-docs | ✅ pass | 4s |
| protected-docs | ✅ pass | 5s |
| no-ai-attribution | ✅ pass | 7s |
| Graphify Formal Verification | skipped (external, not configured) | — |

## B5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `test_civic_intake.py::test_a_queued_report_becomes_a_ticket` failed when run after the new integration test (`zone_id` 1 instead of its own) | The first version seeded the whole manifest into the shared integration DB; its Downtown zone overlaps the intake test's Tahrir zone | `test_civic_workflow.py` creates only its own department, category, a zone in Aswan, two crews and their members, and removes them on teardown. Passes in the task order, the reverse order, and the whole folder |
| 2 | Web typecheck failed after `gen:api`: `features/civic-map/test/fixtures.ts` lacks `work_order` | The new field was required in the generated type | `TicketDetailOut.work_order` has `default=None`: always sent, optional in the schema (additive change). No frontend file was edited (B6 #2) |
| 3 | Unit tests could not import a sibling fakes module | `--import-mode=importlib` | Fakes in `tests/support/civic_workflow_fakes.py` (B2) |
| 4 | `Row.t` deprecation in the integration test | Column alias `t` clashes with `Row.t` | Renamed the aliases |

## B6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `test_category_fallback.py::test_fifty_timed_out_reads_leak_no_connection` (P3-06, not a P5-01 file) fails in every full local run on this Windows laptop at its last read (`CategoryCatalogUnavailableError` after the proxy thaws: one fresh connection must open and read within 0.3 s) | Local only, as far as I can tell. It passes alone (10/10), with any part of `test_api_workflow.py`, and in 3/3 runs of the same 6-file set on both `dev` and this branch. It fails only after the full volume of API tests before it. About 1,100 TIME_WAIT sockets after the run point to Docker Desktop port forwarding slowing new connections. No leaked sessions were found (`pg_stat_activity` empty, fresh connects ~30 ms) | CI on Linux passed it (`backend` green on #53). If it bothers local runs, the owner of P3-06 could widen that bound; I did not edit the test |
| 2 | `TicketDetailOut.work_order` is optional in the OpenAPI schema (always present in responses) | TypeScript: `work_order?: TicketWorkOrderOut \| null`; mobile DTOs should treat a missing key as `null` | None; it is the additive form of §20.3 |
| 3 | A distance just over 50 m reads "50.0 m (limit 50 m)" | The rule compares unrounded and shows rounded (approved); P5-03 must not assume the shown value is > 50 | P5-03: show the server's `detail` as-is |
| 4 | `ACTIVE_WORK_ORDER_EXISTS` carries no extension member | §20.3 names none | — |

## B7. Manual human steps needed
- [ ] After P5-02 is merged: rerun the AC5 pushes and confirm the worker renders `WORK_ORDER_ASSIGNED` / `TICKET_RESOLVED` (B4b).

## B8. Contract & architecture checks
- [x] No endpoint, field, state or error code invented. Routes, codes and shapes are those of §20.3; audit actions are those of §20.2 (`TICKET_TRIAGED`, `TICKET_REJECTED`, `TICKET_ASSIGNED`, `TICKET_REASSIGNED`).
- [x] `lint-imports`: 9 kept. The domain files import no framework or driver.
- [x] No PII. Push params are template params only. Audit details: severity, from_status, crew ids, work-order id. `work_order` never shows `assigned_by`.
- [x] OpenAPI and web types regenerated and committed
- [x] No AI attribution; commits by `zeyadx911`
- [x] No kernel file, P5-02 file or migration touched

## B10. Notes for P5-02 / P5-03 / P5-05 (real responses from the API tests, ids illustrative)

**Wiring:** `SqlUnitOfWork(db, SqlAssignmentTx)` in `civic/main.py`; P5-02 adds its own `SqlUnitOfWork(db, SqlFeedbackTx)` next to it.

**`WorkOrderOut`** (`201` assign, `200` status / completion):
```json
{
  "id": "c3cb8805-7ab5-4b7a-8be9-401dfd387dbc",
  "ticket_id": "0a6f1c3b-ad0a-471a-b33d-075df9abd203",
  "crew_id": 1,
  "status": "ACTIVE",
  "ticket_status": "ASSIGNED",
  "assigned_at": "2026-12-09T01:17:15.750231Z",
  "completed_at": null
}
```
**`GET /work-orders/mine?lat=30.0444&lng=31.2357`** → `{items: [WorkOrderItem]}`:
```json
{
  "items": [
    {
      "id": "c3cb8805-7ab5-4b7a-8be9-401dfd387dbc",
      "ticket_id": "0a6f1c3b-ad0a-471a-b33d-075df9abd203",
      "crew_id": 1,
      "status": "ACTIVE",
      "ticket_status": "ASSIGNED",
      "assigned_at": "2026-12-09T01:17:15.750231Z",
      "completed_at": null,
      "category_id": 1,
      "severity": "MEDIUM",
      "location": { "lat": 30.044399997384474, "lng": 31.23652950293025 },
      "landmark_text": "next to the kiosk",
      "distance_m": 80.0
    }
  ]
}
```
**`OUTSIDE_GEOFENCE`** (completion 63.4 m from the pin):
```json
{
  "type": "https://citypulse.local/problems/outside-geofence",
  "title": "Photo taken outside the work site",
  "status": 422,
  "detail": "The completion photo was taken 63.4 m from the ticket location (limit 50 m).",
  "instance": "/api/civic/work-orders/8bc90917-532a-43aa-81d5-934bfdf19c60/completion",
  "code": "OUTSIDE_GEOFENCE",
  "trace_id": "<trace id>",
  "retryable": false,
  "errors": [
    {
      "field": "capture_location",
      "code": "OUTSIDE_GEOFENCE",
      "message": "The completion photo was taken 63.4 m from the ticket location (limit 50 m)."
    }
  ],
  "distance_m": 63.4
}
```
**`TICKET_INVALID_TRANSITION`:** see Part A §10 (`current_status` member).

**Ticket detail addition:** `"work_order": {"id", "crew_id", "status", "assigned_at", "completed_at"}` or `null`.

**Completion request** (P5-03): `{"media_key": "uploads/{sub}/{uuid}.jpg", "capture_location": {"lat", "lng", "accuracy_m" (0–10000)}, "captured_at": "…Z"}`. A naive timestamp → 422. Error order as in B1.
