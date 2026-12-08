# P5-01 — Completion Report

| Field | Value |
|---|---|
| Task | P5-01 — Civic Workflow: kernel (Part A) · API (Part B) |
| Member | Zeyad Mohamed (`zeyadx911`) |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | Part A: `feat/P5-01-civic-workflow-kernel` @ `816d05f` (+ this report commit) · Part B: not started |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/52 |
| Rebased on `origin/dev` at | `7d7fd9c` (docs/P5-kickoff merge, #50) |
| Overall status | Part A ✅ Complete · Part B ⏳ not started |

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

Not started. It branches from `dev` after Part A is merged (`feat/P5-01-civic-workflow-api`).
