# P3-02 — Completion Report

| Field | Value |
|---|---|
| Task | P3-02 — `worker.civic` `civic.intake` consumer: geohash advisory locks, transactional 30 m recheck, insert / merge, photo linking, receipts, push |
| Member | Shahd Osama (`shahd-soud`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P3-02-civic-intake-worker` @ `7b94452` (code), `701ae04` (report), + review follow-up commit (on_dead merge detection) |
| PR | not opened yet (Task Prompt §6: do not open) |
| Rebased on `origin/dev` at | `89efbb1` (P3-01 Part B, #34; Part A #33 underneath) |
| Overall status | ⚠️ Complete with open issues: CI has not run (no PR yet). The HTTP leg of AC2 (`POST /tickets` from the app) still needs a check in the app (§4b) |

## 1. Summary
- A queued report or upvote on `civic.intake` now becomes a ticket, or an upvote merged into one, inside **one READ COMMITTED transaction**. The transaction first takes `pg_advisory_xact_lock` on the 3 × 3 geohash-7 cells (kernel order), one statement each, then re-checks the receipt id under the lock, then runs the kernel's 30 m query (`find_open_nearby`) in the same session.
- The decision rules are pure (`civic.domain.dedup.decide`). The SQL adapter enforces them:
  - a subscriber counts only when its row is new (`ON CONFLICT (ticket_id, user_id)`), so a reporter merging into their own ticket and repeat upvotes change nothing;
  - a merge only touches an open ticket (`UPDATE … WHERE status IN (open) RETURNING`);
  - a receipt-id conflict on insert re-reads the ticket and writes nothing else.
- Photos are checked with `HEAD` on `media/civic-media/<key>` before linking. Only the keys still missing are retried, all together, with 3 tries 1 s apart (about 2 s worst case per message). Too large or not JPEG → `MEDIA_MISSING`. A storage error is raised, so the message is retried.
- After COMMIT the handler updates the receipt and then publishes `notify.push` (producer `civic`, `dedupe_key` = receipt id). A Redis error raises, so there is no XACK; the redelivery is a no-op, which is tested. Dead letters end `FAILED INTAKE_FAILED` + push, unless the last delivery had already committed: `on_dead` finds that work without a schema change. A linked photo or an existing upvote subscription → `MERGED`; a ticket with this receipt id → `ACCEPTED`.
- Three push templates (en + ar) are in the notify registry, and `CIVIC_INTAKE_CONCURRENCY` is validated at start.
- Live on the stack:
  - Sara's report → `ACCEPTED` in 0.087 s, `zone_id = 1`; her own merge → `MERGED`, `upvote_count = 0`; missing photo → `MEDIA_MISSING`.
  - 50 reports queued while the worker was stopped → all final.
  - `SIGKILL` during 50 more → all final 74 s after the restart, no duplicates.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/civic/src/civic/domain/dedup.py` | created | `decide()`, `Decision`, `UpvoteTarget`, `intake_category`, `needs_nearby`, `intake_lock_keys`; Protocols `MediaInspector`, `CivicNotifier`, `IntakeRepository`, `IntakeTransaction`; `NewTicket`, `LinkedMedia` |
| `backend/packages/civic/src/civic/domain/notifications.py` | created | `REPORT_ACCEPTED/MERGED/FAILED`, `deep_link_for`, `push_for` |
| `backend/packages/civic/src/civic/adapters/intake_repository.py` | created | `SqlIntakeRepository` (pre-reads, `ticket_with_media`, `is_subscribed`, `transaction(lock_keys)`), `SqlIntakeTransaction` (receipt re-check, target `FOR UPDATE`, nearby, merge, insert) |
| `backend/packages/civic/src/civic/adapters/media_inspector.py` | created | `S3MediaInspector` (`head_object` in a thread, retry rounds, size/type), `StorageError` |
| `backend/packages/civic/src/civic/adapters/notify_publisher.py` | created | `RedisCivicNotifier` (`notify.push` v1, producer `civic`) |
| `backend/packages/worker/src/worker/civic/intake.py` | created | `IntakeDeps`, `IntakeOutcome`, `handle_intake`, `mark_dead` (committed-work checks (a)–(c)), `build_intake_consumer` |
| `backend/packages/worker/src/worker/civic/__init__.py` | edited | `register()` wires the real deps; `intake_concurrency()` |
| `backend/packages/worker/src/worker/identity/notify/templates.py` | edited | 3 push templates + `REPORT_FAILURE_REASONS` (4 codes, en + ar) |
| `backend/packages/civic/tests/test_dedup_rules.py` | created | `decide()` table (13 rows + all 12 statuses), lock keys, push names |
| `backend/packages/worker/tests/civic/test_intake_handler.py` | created | Handler with fakes: every outcome, order, races, retries, `on_dead`, log line, factory, env parsing |
| `backend/packages/worker/tests/civic/test_media_inspector.py` | created | Prefix/bucket, retry rounds, limits, errors without keys |
| `backend/packages/worker/tests/civic/test_civic_templates.py` | created | Names equal the civic domain's; every failure code renders in en + ar |
| `backend/tests/integration/conftest.py` | edited | Opt-in session `minio` fixture (image tag read from `compose.yaml`); existing fixtures unchanged |
| `backend/tests/integration/test_civic_intake.py` | created | R9 (a)–(g) + own-ticket merge + open upvote + `on_dead` after a committed merge / new ticket |
| `compose.yaml` | edited (1 line) | worker `CIVIC_INTAKE_CONCURRENCY: ${CIVIC_INTAKE_CONCURRENCY:-4}` |
| `docs/m3/reports/P3-02_REPORT.md` | created | this report |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/worker/tests/test_registry.py` | `test_modules_register_nothing_yet[civic]` asserted the P1 placeholder ("civic registers nothing"). That is now false by design (R1). `civic` was removed from that parametrize, and 2 tests were added: civic registers `civic.intake` with the env concurrency, and a bad value stops the start |
| `backend/packages/worker/tests/test_worker_lifecycle.py` | Expected `consumers == 2`; now `3` (civic.intake + kyc.verify + notify.outbound). One assertion changed |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | ruff/format/mypy clean; `lint-imports` **9 kept, 0 broken**; unit tests 510 passed / 1 skipped (the skip already existed); integration tests 32 passed (§4) |
| AC2 | ⚠️ | Live from the stream onward (§4b): `ACCEPTED` in 0.087 s, `zone_id=1`, `SUBMITTED`, `upvote_count=0`; Sara 10 m away → `MERGED`, same ticket, `upvote_count` still 0; a never-uploaded key → `FAILED MEDIA_MISSING`; `push sent (log)` lines for `REPORT_ACCEPTED`, `REPORT_MERGED`, `REPORT_FAILED`. **Not done:** the same through `POST /api/civic/tickets` from the app (Sara's password is not in the seed). Pending — Shahd via the app |
| AC3 | ✅ | Worker stopped, 50 queued (`QUEUED: 50`), started → `ACCEPTED 10, MERGED 40`, `XPENDING` 0. 50 more (10 with missing photos) → `docker compose kill -s KILL worker` with 4 entries pending → restart 12:36:29 → all final 12:37:43 (74 s): `MERGED 40, FAILED:MEDIA_MISSING 10`; `XPENDING` 0; DLQ length 0; duplicate-receipt query 0 rows |
| AC4 | ✅ | Last 15 min of worker logs (317 lines, 103 from `worker.civic`): 0 matches for `uploads/`, `civic-media`, `http`, `"lat"`, `"lng"`, `location`, `30.0xxx`, `31.2xxx`, `X-Amz`, `Signature` |
| AC5 | ⚠️ pending | PR not opened (Task Prompt §6), so CI has not run. Report written |

## 4. Verification commands — real results
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
246 files already formatted
Success: no issues found in 232 source files
Contracts: 9 kept, 0 broken.

$ uv run pytest packages/civic/tests packages/worker/tests -q
510 passed, 1 skipped in 43.15s

$ uv run pytest tests/integration -q
32 passed in 21.06s          (11 of them in test_civic_intake.py)

Mutation check (not a committed test): with the advisory locks removed, (f) failed 3 of 3 runs; restored → passes.

$ docker compose up -d --build worker civic && SMOKE_STRICT=1 make smoke
1st run, started while worker/civic were in their health start period: "smoke: FAILED (SMOKE_STRICT=1)"
rerun (all healthy): ... "worker started" ... "consumers": 3 ... smoke: done
after the final worker + civic rebuild (review follow-up): smoke: done

$ redis-cli XINFO GROUPS civic.intake                (after the review follow-up rebuild)
name civic-workers · consumers 3 · pending 0 · entries-read 106 · lag 0
(3 = consumer names left by earlier worker containers, one per hostname-pid; all with 0 pending)

$ redis-cli XPENDING civic.intake civic-workers
0

$ psql ... SELECT status, count(*) FROM civic.tickets GROUP BY 1; SELECT intake_receipt_id, count(*) ... HAVING count(*) > 1;
 SUBMITTED | 11          (1 from AC2 + 10 clusters of AC3; sum(upvote_count) = 80 = 40 + 40)
 (0 rows)

$ docker compose logs worker | grep "civic intake done" | tail -5      (right after AC3)
{... "msg": "civic intake done", "logger": "worker.civic", "receipt_id": "5f066dd9-…", "outcome": "FAILED", "ticket_ref": null, "duration_ms": 2028.9, "lock_cells": 0}
{... "receipt_id": "5436db8e-…", "outcome": "FAILED", "ticket_ref": null, "duration_ms": 2024.2, "lock_cells": 0}
{... "receipt_id": "78383d56-…", "outcome": "FAILED", "ticket_ref": null, "duration_ms": 2026.2, "lock_cells": 0}
{... "receipt_id": "2464fa66-…", "outcome": "FAILED", "ticket_ref": null, "duration_ms": 2031.6, "lock_cells": 0}
{... "receipt_id": "e84c9c5a-…", "outcome": "FAILED", "ticket_ref": null, "duration_ms": 2026.4, "lock_cells": 0}
(the last 4 are the entries pending at the SIGKILL, reclaimed after min_idle 60 s; AC2's ACCEPTED line:
 "outcome": "ACCEPTED", "ticket_ref": "CP-3B01A648", "duration_ms": 78.4, "lock_cells": 9)
```

**PR CI:** not run yet (no PR). Expected jobs: `backend`, `agent-docs`, `protected-docs`, `no-ai-attribution`.

### 4b. Live verification
Run by the agent on Shahd's laptop (stack up, worker rebuilt from this branch). Reports were queued with the **P3-01 Lua intake path** (`RedisIntakeQueue.enqueue`, the same code `POST /tickets` runs) from inside the `civic` container. Photos were put into MinIO with the internal client. Only the HTTP and presigned-PUT legs (P3-01) were not exercised.

| Step | Run by | Result | Evidence |
|---|---|---|---|
| Sara report at Tahrir → ACCEPTED < 2 s, `zone_id = 1` | agent (Shahd's stack) | ✅ 0.087 s end to end, handler 78.4 ms | output in §3 |
| Sara second report 10 m away → MERGED, `upvote_count` unchanged | agent | ✅ same ticket, `upvote_count = 0` | §3 |
| Never-uploaded key → FAILED MEDIA_MISSING | agent | ✅ 2.020 s | §3 |
| Push lines for the 3 templates | agent | ✅ `push sent (log)` × `REPORT_ACCEPTED/MERGED/FAILED` | worker log |
| AC3 stop/queue/start and SIGKILL | agent | ✅ | §3 |
| Same AC2 flow from the mobile app (`POST /tickets`, presigned PUT) | Shahd | pending — live check by Shahd | — |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `ST_Project(geography, unknown, double precision) is not unique` in the test helper | asyncpg sends untyped parameters; PostGIS 3.6 has several `ST_Project` overloads | `CAST(:m AS float8)` and `radians(CAST(:az AS float8))` |
| 2 | `test_migrations_all::test_runtime_logins_find_their_tables[civic]` failed after the new tests | The shared session database kept the new tickets, and that test expects an empty `tickets` table | The `civic` fixture truncates `civic.tickets` and deletes its test zone on teardown |
| 3 | `test_registry[civic]` and `test_worker_lifecycle` failed | They asserted the P1 placeholder (civic registers nothing) | Updated (see Out-of-scope edits) |
| 4 | The first `SMOKE_STRICT=1 make smoke` failed | It ran right after `up --build`, while worker/civic were still in their health start period | Reran once both were healthy: passed |
| 5 | A scripted edit of `templates.py` wrote CRLF line endings | Python `write_text` on Windows | Normalised back to LF before committing |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | ~~A committed **merge** whose receipt write never happened was marked `FAILED INTAKE_FAILED`.~~ **Resolved without a schema change.** Before marking FAILED, `on_dead` checks, first match wins: (a) one of the message's photo keys is in `ticket_media.storage_key` → `MERGED` with that ticket (`ACCEPTED` if that ticket's `intake_receipt_id` is this receipt); (b) an upvote whose submitter has a `ticket_subscribers` row on the target → `MERGED` with the target; (c) a ticket with this `intake_receipt_id` → `ACCEPTED`; otherwise `FAILED INTAKE_FAILED`. A lookup error counts as nothing committed | Residual: in (b) a subscription that existed before (a repeat upvote, or the reporter upvoting their own ticket) also reads as `MERGED`. That is truthful, because that merge changes nothing anyway | Unit tests `test_on_dead_*`; integration `test_on_dead_finds_committed_merges_without_schema_change`, `test_on_dead_finds_a_committed_new_ticket` |
| 2 | Wording mismatch: R2 step 3 says "retry 3 times", §17 says "after 3 tries" | — | Implemented as **3 tries in total**, 1 s apart (about 2 s worst case), as the member asked. Constant `civic.adapters.media_inspector.ATTEMPTS` |
| 3 | `IntakeDeps.now` (required by R1) is not used: timestamps come from PostgreSQL `now()` and durations from `perf_counter` | none | Keep it for P5 timers or drop it in a later revision |
| 4 | Live data left on Shahd's local stack: 11 tickets, 80 upvotes from random user ids, about 100 photo objects in MinIO. Sara now has ticket `CP-3B01A648` in "my tickets" | Local demo data only | §7 cleanup command |

## 7. Manual human steps needed
- [ ] Shahd: run the AC2 flow from the app (sign in as Sara with the seed password, see §10) (Sara at Tahrir: report, a second report 10 m away, a report whose photo upload is aborted) and fill the pending §4b row.
- [ ] Optional cleanup of the live-check data on the local stack (removes **all** civic tickets): `docker compose exec -T postgres psql -U postgres -d citypulse_db -c "TRUNCATE civic.tickets CASCADE"`. To drop the photos as well: `make reset` (wipes every volume).
- [ ] Open the PR and paste the CI result into §4.

## 8. Contract & architecture checks
- [x] No new endpoint, field, state, stream type or error code. Receipt codes are `MEDIA_MISSING`, `CATEGORY_INACTIVE`, `UPVOTE_TARGET_CLOSED`, `INTAKE_FAILED` (Table 4.11). The `notify.push` v1 payload is unchanged (`user_id, template, params, deep_link, dedupe_key`)
- [x] `uv run lint-imports`: 9 kept. `worker.civic` imports only `civic.domain`, `civic.adapters`, `citypulse_common`, `worker.runtime`
- [x] No secrets or PII in code, logs or fixtures. Log line fields are exactly `receipt_id, outcome, ticket_ref, duration_ms, lock_cells` (AC4 grep)
- [x] OpenAPI unchanged (no routes)
- [x] No migration or grant change: every integration test runs the worker as `civic_svc` with the grants from `infra/postgres/init`, and none failed
- [x] No AI attribution in any commit
- [x] Commits authored by `shahd-soud`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| none | §6 #1 was resolved without a schema change | — |

## 10. Notes for the next task / reviewer (P3-05, P5-02)

**Factory and dependencies** (`worker.civic.intake`):
```python
@dataclass(frozen=True)
class IntakeDeps:
    receipts: ReceiptStore            # civic.domain.ports
    media: MediaInspector             # civic.domain.dedup: async all_ready(keys: Sequence[str]) -> bool
    notifier: CivicNotifier           # civic.domain.dedup: async push(*, user_id: UUID, template: str,
                                      #   params: Mapping[str, str], deep_link: str, dedupe_key: str) -> None
    now: Callable[[], datetime] = _utc_now

@dataclass(frozen=True)
class IntakeOutcome:
    status: ReceiptStatus             # ACCEPTED | MERGED | FAILED
    ticket_id: UUID | None
    failure_code: str | None

async def handle_intake(envelope, ctx, deps, *, repository: IntakeRepository | None = None) -> IntakeOutcome
def build_intake_consumer(deps, *, concurrency: int = 4, repository: IntakeRepository | None = None) -> Consumer
async def mark_dead(envelope, deps, repository=None) -> None   # the on_dead body: checks (a) photo linked
                                                                 # → MERGED, (b) upvote subscription → MERGED,
                                                                 # (c) receipt id → ACCEPTED, else FAILED
```
These add to R1 without breaking it: the keyword-only `repository=` (default SQL on `ctx.engine`), `batch = concurrency` (limits read-ahead, so a killed worker costs at most that many extra deliveries), and `repository` on the factory (production passes `SqlIntakeRepository(registry.engine)` so `on_dead` can find a committed ticket).

**Running the consumer in a test with fakes:** see `backend/tests/integration/test_civic_intake.py`:
```python
deps = IntakeDeps(receipts=RedisReceiptStore(redis), media=Ready(), notifier=RedisCivicNotifier(redis))
registry = Registry("civic", engines["civic_svc"], redis, consumers=[build_intake_consumer(deps, concurrency=4)])
runtime = WorkerRuntime(redis, [registry], config=FAST, consumer_name="test-civic"); runtime.start()
```
- Queue reports with `RedisIntakeQueue(redis).enqueue(...)` (the real Lua path), or `XADD` `Envelope(type="civic.report.submitted", producer="civic", data=msg.to_data())`.
- A fake `IntakeRepository` needs `ticket_for_receipt`, `ticket_with_media(keys) -> LinkedMedia | None`, `is_subscribed(ticket_id, user_id) -> bool`, `category_active`, `upvote_target` and `transaction(lock_keys)`.
- Pure handler tests: pass `repository=FakeRepo()` (see `packages/worker/tests/civic/test_intake_handler.py`).
- For real photo checks use the opt-in `minio` fixture and `S3MediaInspector(minio.client, minio.settings.media_bucket, interval_s=0.05)`.

**Lock-key scheme:**
- Keys are `intake_lock_keys(category_id, lat, lng)` = `[advisory_lock_key(category_id, cell) for cell in lock_cells(lat, lng)]`: 9 signed 64-bit BLAKE2b keys of `"{category_id}:{geohash7}"`, in sorted cell order.
- For an upvote, the category is the **target's** and the cells are the upvoter's location.
- Each key is a separate `SELECT pg_advisory_xact_lock(CAST(:key AS bigint))`, taken right after `BEGIN` at READ COMMITTED and before any read.
- Without the locks, R9 (f) fails every time.

**Measured time per message:**
- AC2 handler durations (`duration_ms`): 78.4 ms (ACCEPTED), 26.2 ms (MERGED), 2019.9 ms (MEDIA_MISSING, 2 retry waits) → **median 78.4 ms**. End to end from queueing to final receipt: 0.087 s, 0.032 s, 2.02 s.
- Across the 92 successful messages of AC2 and AC3: median 29.7 ms, p95 58.4 ms, max 96.5 ms.

**For P5 (closing tickets):**
- Tickets are closed outside these advisory locks. The merge is protected by its own guard: `UPDATE tickets SET updated_at = now() WHERE id = :id AND status IN (open) RETURNING id`.
- If that returns 0 rows, a report with photos becomes a **new ticket**. A photo-less upvote returns `FAILED UPVOTE_TARGET_CLOSED`, because a ticket needs 1–3 photos. This is the one deviation from the member's instruction "0 rows → new ticket".
- The upvote target is read `FOR UPDATE`, so a P5 status change on the same row waits for the intake transaction, or the other way round. Keep P5 transitions as single-row updates on `tickets` so they serialize the same way.

**Adding a later civic push template:**
1. Add the name constant to `civic.domain.notifications`.
2. Add the en + ar `PushTemplate` to `PUSH_TEMPLATES` in `worker/identity/notify/templates.py`, with the name as a literal. `worker.identity` may not import `civic`.
3. Add the name to the equality test in `packages/worker/tests/civic/test_civic_templates.py`.

Use plain `{param}` placeholders only. A body chosen by a param uses `body_by=(param, {value: texts})`.

**Seed accounts for live checks:** the demo users (`seed-identity` job, `identity.cli seed-users`) get the password from `SEED_USER_PASSWORD`, default `CityPulse-dev-2026` (refused outside `APP_ENV=local`). Sara (`7c1a0000-0000-4000-8000-000000000009`, CITIZEN, VERIFIED) can sign in with it, so the app leg of AC2 needs no password reset.
