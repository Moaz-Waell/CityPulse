# P2-03 — Completion Report

| Field | Value |
|---|---|
| Task | P2-03 — `notify.outbound` worker: templates, SMS (console / Android gateway), push (log / FCM), retries, breaker, OTP deletion |
| Member | Youstina Mamdouh (`YoustinaM`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P2-03-notify-outbound` @ `c82b392` (implementation) + report commit |
| PR | not opened yet |
| Rebased on `origin/dev` at | `27c98e8` (P2-01 merged; `origin/dev` unchanged at the final fetch) |
| Overall status | ⚠️ Complete with open issues: AC3 "real SMS received" half pending (needs the gateway phone); `.env.example` placeholders not added (see §6 #1); PR CI pending |

## 1. Summary
- **Consumer.** `notify.outbound` / group `notify-workers`, `concurrency=4`, types `notify.sms` v1 and `notify.push` v1, registered by `worker.identity.register`.
  - Each entry goes: validate → dedupe check (`EXISTS identity:notify:{dedupe_key}`) → render → resolve the phone → send → `SET … NX EX 86400` → (OTP) `XDEL`.
  - A duplicate is acked without sending.
  - An unknown type, a bad payload or a bad template is a `PermanentError`, dead-lettered at once with no retries.
- **Templates.** One registry in `templates.py`, English + Arabic, keyed by the `identity.domain.jobs` constants: SMS `OTP_SIGNUP` / `OTP_RESET`, push `KYC_VERIFIED` / `KYC_REJECTED`. `KYC_REJECTED` has one plain-language reason for each of the 5 Table 4.11 codes, followed by "Open the app to try again."
  - Rendering is a restricted `{name}` substitution. A missing param or an unknown name is permanent.
- **SMS providers.**
  - `console`: with `APP_ENV=local`, prints `OTP for +20…NN: 123456` straight to stdout (flushed) and nothing else. In any other environment, and for every non-OTP SMS, it logs only `sms sent (console)` plus the template.
  - `android_gateway`: `httpx` `POST {SMS_GATEWAY_URL}/messages`, basic auth, `{"textMessage":{"text"},"phoneNumbers":[E.164]}`. A 2xx with an `id` counts as sent.
  - `to.user_id` is resolved through identity's `SqlUserRepository.get_by_id`. An unknown or inactive user is logged and acked.
- **Push providers.**
  - `log`: logs the template + `user_id` only.
  - `fcm`: lazy `firebase_admin`, initialised once from `/run/secrets/fcm_service_account`. Sends one message per token from the real `DeviceTokenRepository.list_for_user`, with `notification{title,body}`, `data{template,deep_link,…params}` and Android priority high.
  - A dead token is removed with `delete_token` and the loop continues; zero tokens means ack. A missing service account or the `{}` placeholder logs `fcm unavailable` once, then the message is retried and dead-lettered.
- **Resilience (Table 4.12).** 5 s timeout per call. 3 retries at 0.5/1/2 s for timeouts, connection errors, 5xx and 429 (`Retry-After` honoured, capped at 5 s). Other 4xx are permanent.
  - Each provider has a breaker: 5 consecutive failed calls open it for 60 s, then half-open lets one trial through.
  - While the breaker is open the handler raises, so the runtime redelivers and dead-letters after 5 deliveries.
- **OTP hygiene (D6-8).** A sent OTP is `XDEL`'d.
  - A dead-lettered OTP reaches `notify.outbound.dlq` with `params.code = "***"` and the phone masked to `+20…NN`, and the original is `XDEL`'d in the same `MULTI`.
  - A replayed redacted OTP is dropped, not sent as `***`.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/worker/src/worker/identity/notify/__init__.py` | created | `NotifySettings` (adds `sms_gateway_username`, `sms_gateway_password: SecretStr`), provider selection, `build_notify_consumer` |
| `…/notify/handler.py` | created | `NotifyHandler` (R1, R3 user lookup, R5 `XDEL`), payload models, `scrub_dead_letter` |
| `…/notify/templates.py` | created | Template registry (R2) |
| `…/notify/sms.py`, `sms_console.py`, `sms_android_gateway.py` | created | SMS port + providers (R3) |
| `…/notify/push.py`, `push_log.py`, `push_fcm.py` | created | Push port + providers (R4) |
| `…/notify/resilience.py` | created | `call_with_retries`, `CircuitBreaker`, error classes (R6) |
| `…/notify/dedupe.py` | created | `identity:notify:{key}` check/mark (R1) |
| `backend/packages/worker/src/worker/identity/__init__.py` | edited | Registers the notify consumer |
| `backend/packages/worker/src/worker/runtime/consumer.py` | edited | `PermanentError` → immediate dead letter; optional `Consumer.scrub` hook (fail-closed if it raises) |
| `backend/packages/worker/src/worker/runtime/dlq.py` | edited | `dead_letter(..., delete_source=False)`: optional `XDEL` of the original in the same `MULTI` |
| `backend/packages/worker/src/worker/runtime/__init__.py` | edited | Exports `PermanentError`, `Scrubber` |
| `backend/packages/worker/tests/conftest.py` | created | Shared fakes (`fx` fixture) |
| `backend/packages/worker/tests/test_notify_{templates,sms,push,resilience,handler}.py` | created | R8 unit/contract tests |
| `backend/packages/worker/tests/test_consumer_scrub.py` | created | Runtime hooks, incl. "no scrub = unchanged" |
| `backend/packages/worker/tests/test_registry.py`, `test_worker_lifecycle.py` | edited | identity now registers 1 consumer |
| `compose.yaml` | edited | Worker env `SMS_GATEWAY_USERNAME`, `SMS_GATEWAY_PASSWORD` (empty by default) |
| `backend/tests/integration/test_notify_outbound.py` | created | Real-Redis tests: OTP `XDEL` + 0 pending; DLQ redaction + original deleted |
| `docs/m3/reports/P2-03_REPORT.md` | created | This report |

`pyproject.toml` / `uv.lock`: unchanged. `httpx`, `firebase-admin` (worker) and `respx` (dev) were already pinned.

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/worker/src/worker/runtime/{consumer,dlq,__init__}.py` | Allowed by fence row 3 for R5, and approved by the member for `PermanentError` too. All three additions are opt-in and no-op by default (`test_without_scrub_the_dead_letter_is_unchanged`). |
| `backend/tests/integration/test_notify_outbound.py` | R8 asks for the R5 tests "via the P1-04 harness", and the testcontainers Redis fixtures live in `backend/tests/integration/conftest.py` |
| `backend/packages/worker/tests/test_registry.py`, `test_worker_lifecycle.py` | Inside `packages/worker/tests/**`. Listed because they are existing files that change with the first real consumer (P1-04 §10) |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ (local) | §4: ruff, format, `mypy` (155 files), `lint-imports` **9 kept**, 126 worker tests, 21 integration tests. PR CI not run yet. |
| AC2 | ✅ | §4 "AC2": `POST /otp/request` → 202 → worker prints `OTP for +20…99: ******` (code starred here) within 2 s; `XLEN notify.outbound` = 0; `notify-workers` pending 0, lag 0 |
| AC3 | ⚠️ half | **Failure half ✅** live, without the phone (§4 "AC3"): retries at 0.5/1/2 s, breaker opened, dead-lettered after 5 deliveries with `code` redacted. **"Real SMS received" half: pending.** Needs the team gateway phone + a rotated password; checked at Gate G3 if not done before. |
| AC4 | ✅ | §4 "AC4": `XADD` of a `notify.push` `KYC_REJECTED` → `push sent (log)` with template + user_id only, pending 0. FCM path covered by `test_notify_push.py` (fake `messaging`). |
| AC5 | ✅ | §4 "AC5": worker log grep → 0 full phone numbers, 0 SMS text, 0 tokens/JWT, 0 `params`; 1 masked local OTP line |
| AC6 | ⏳ | Report written. PR not opened (per the task instructions), so CI results are pending. |

## 4. Verification commands — real results
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
168 files already formatted
Success: no issues found in 155 source files
Contracts: 9 kept, 0 broken.

$ uv run pytest packages/worker/tests -q
126 passed in 6.70s

$ uv run pytest tests/integration -q
21 passed in 16.35s        (incl. test_notify_outbound.py: 2 passed)

$ cd .. && docker compose up -d --build worker && SMOKE_STRICT=1 make smoke
# `make` is not installed in this Git Bash, so the target was run directly: SMOKE_STRICT=1 bash infra/scripts/smoke.sh
# First run FAILED on gateway checks: this laptop's gateway container was a stale image (3 Dec, before
# P1-06) and identity was restarting. After `docker compose up -d --build` of the whole stack:
GET /api/identity/openapi.json -> 200 · civic 200 · emergency 200 · jwks 200
GET / -> console · /assets/index-*.js 200 · /civic 200 · /api/nope 404 · /api/emergency/nope 404
== worker  {"msg": "worker started", "modules": ["civic","identity","emergency"], "consumers": 1, "timers": ["dlq-trim"]}
smoke: done

$ docker compose exec -T redis sh -c '… redis-cli XINFO GROUPS notify.outbound'
name notify-workers · consumers 1 · pending 0 · last-delivered-id 1796558533836-0 · entries-read 1 · lag 0

$ docker compose logs --tail=60 worker      (relevant lines; local console provider)
OTP for +20…99: ******                                   ← code starred in this report
{"msg": "sms sent", "logger": "worker.identity.notify", "template": "OTP_SIGNUP", "entry_id": "1796558533836-0", "provider": "console"}
```

**AC2** — `POST /api/identity/otp/request {"phone_number":"01*******99","purpose":"SIGNUP"}` → `202`. Two seconds later: the OTP line above, `XLEN notify.outbound` → `0`, group `notify-workers` pending `0`.

**AC4**
```text
$ redis-cli XADD notify.outbound "*" type notify.push v 1 producer identity trace_id ac4-check occurred_at … data '{"user_id":"9d1a…0001","template":"KYC_REJECTED","params":{"rejection_code":"FACE_MISMATCH"},"deep_link":"citypulse://kyc","dedupe_key":"ac4-1"}'
1796558545452-0
{"msg": "push sent (log)", "template": "KYC_REJECTED", "user_id": "9d1a0000-0000-4000-8000-000000000001"}
{"msg": "push handled", "template": "KYC_REJECTED", "entry_id": "1796558545452-0", "provider": "log"}
pending 0 · lag 0
```

**AC5**
```text
worker log: full phones 0 · SMS text 0 · tokens/JWT 0 · "params" 0 · masked OTP lines 1
```
This live grep covers the console-mode container. The gateway-mode container's logs (AC3) were discarded when the worker was recreated with the defaults. The gateway path is covered by `test_gateway_logs_no_phone_text_code_or_password`, which checks the raw log records for the phone, code, text and password.

**AC3 (failure half)** — worker restarted with `SMS_PROVIDER=android_gateway SMS_GATEWAY_URL=http://127.0.0.1:9` and dummy non-empty `SMS_GATEWAY_USERNAME`/`PASSWORD`. Empty credentials would take the "not configured" path, which the breaker does not count. Then `POST /otp/request` (`01*******98`):
```text
(Attempt lines as displayed, cut at 230 characters during the run. The gateway sender turns every
httpx transport error into TransientError before it is logged, and the delivery-1 "handler failed"
line showed TransientError. The full lines could not be re-read: the worker was recreated afterwards.)
12:03:01.298 provider call failed  provider android_gateway  error TransientError (connection refused)  attempt 1
12:03:01.818 … attempt 2   (+0.5 s)
12:03:02.826 … attempt 3   (+1 s)
12:03:04.833 … attempt 4   (+2 s) → handler failed (delivery 1, TransientError)
12:04:25.268 breaker opened (android_gateway)            ← 5th consecutive failed call (delivery 2)
12:04:25.771 handler failed  deliveries 2  CircuitOpenError
12:05:25.266 handler failed  deliveries 3  CircuitOpenError
12:06:25.277 breaker opened                               ← half-open trial after 60 s failed → open again
12:06:25.779 handler failed  deliveries 4  CircuitOpenError
12:07:25.274 handler failed  deliveries 5  CircuitOpenError
12:07:25.275 entry dead-lettered  entry_id 1796558581195-0  deliveries 5

$ redis-cli XRANGE notify.outbound.dlq - +
1796558845275-0
  type notify.sms · v 1 · producer identity · occurred_at 2026-12-06T12:03:01.194885Z
  data {"to":{"phone_number":"+20…98"},"template":"OTP_SIGNUP","params":{"code":"***","expires_in_min":5},"dedupe_key":"a765af99-…"}
  failed_at 2026-12-06T12:07:25.274522Z · error CircuitOpenError · deliveries 5 · source_id 1796558581195-0
$ redis-cli XRANGE notify.outbound 1796558581195-0 1796558581195-0     → (empty: original XDEL'd)
$ redis-cli XINFO GROUPS notify.outbound                              → notify-workers · pending 0 · lag 0
```
(The one entry left in `notify.outbound` is the AC4 `notify.push`. Non-OTP entries are not deleted; `MAXLEN` trims them.) Afterwards the worker was restarted with the default `console`/`log` providers.

**PR CI (D-M3-17):** pending — the PR is not opened by this task. Add the checks here after the first push.

### 4b. Live verification by proxy
Not needed: Youstina's laptop ran the stack. The only pending live step is AC3 "real SMS received", which needs the gateway phone.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | The console OTP line would be redacted | `citypulse_common.logging` masks `code` and `+20…` on purpose | The console sender writes that one line straight to stdout (flushed), as the logging module's docstring requires; everything else goes through the logger |
| 2 | "Permanent failure → dead-letter, no retries" was impossible | The runtime dead-lettered handler exceptions only after 5 deliveries | `PermanentError` in the runtime (approved) |
| 3 | The DLQ copy of an OTP would keep the code | `dead_letter` copied the raw fields | Optional `Consumer.scrub` hook + `delete_source` `XDEL` in the same `MULTI` (approved) |
| 4 | A replayed redacted OTP would send "code: ***" | `dlq_cli replay` re-queues the scrubbed entry, and dedupe was never set | The handler drops OTPs whose code is `***` (log + `XDEL`) |
| 5 | Log-leak tests could pass falsely | The JSON formatter masks phones and `code`/`token` keys | Tests assert on raw `LogRecord`s (`vars(record)`), with sentinels the formatter would not catch |
| 6 | `mypy` failed on `argon2` | Local venv not synced after P2-01 | `uv sync --all-packages` |
| 7 | First smoke run failed on gateway headers | Stale gateway image on this laptop | Rebuilt the whole stack; smoke passed |
| 8 | `git fetch` failed once (`curl 56 … Connection was reset`) | Network | Retried; `origin/dev` still `27c98e8` |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `.env.example` not edited. The member approved adding `SMS_GATEWAY_URL=`, `SMS_GATEWAY_USERNAME=`, `SMS_GATEWAY_PASSWORD=`, but the agent's permission settings deny reading `.env*` files, so it could not be edited safely | Demo users must know the three variable names (they are in `compose.yaml`/`compose.demo.yaml`) | Member adds the three empty lines in a follow-up commit `chore(infra): add SMS gateway placeholders [P2-03]` |
| 2 | `DEAD_TOKEN_ERRORS` includes `InvalidArgumentError` and `NotFoundError`, as R4 asks ("invalid-token errors"). FCM also raises `InvalidArgumentError` for a malformed *message* | A bad payload would delete every token of that user. The payload shape is fixed by the templates, so the risk is low | Narrow it at Gate G3 once real FCM errors are observed |
| 3 | Every other FCM error (e.g. `PermissionDenied` from a wrong project) is transient | Configuration errors are retried 4× per delivery and trip the breaker before dead-lettering | Acceptable for the prototype; revisit with the live FCM check |
| 4 | Push to several devices is at-least-once | If token 2 fails transiently, the redelivery sends to token 1 again | Acceptable (Table 4.11: retry); per-token dedupe would need a new Redis key, i.e. an architect decision |
| 5 | A gateway 2xx without an `id` is permanent, not retried | The SMS may or may not have left the phone; we avoid a double send | The gateway's optional client `id` could make retries idempotent. Not used, because its format limits are undocumented |
| 6 | AC3 "real SMS received" half not done | Needs the gateway phone on the same Wi-Fi + a rotated password | Run at Gate G3 (or earlier) and add the screenshot to §4 |

## 7. Manual human steps needed
- [ ] Add `SMS_GATEWAY_URL=`, `SMS_GATEWAY_USERNAME=`, `SMS_GATEWAY_PASSWORD=` (empty) to `.env.example` (§6 #1).
- [ ] AC3 live SMS: in the local `.env` (never committed) set `SMS_PROVIDER=android_gateway`, `SMS_GATEWAY_URL=http://<phone LAN IP>:8080`, `SMS_GATEWAY_USERNAME`, and a **rotated** `SMS_GATEWAY_PASSWORD`; then `docker compose up -d worker` and request an OTP for a teammate's phone. Screenshot with the code blurred.
- [ ] Live FCM push: at Gate G3, after P2-05 registers a device. Copy the real service account to `infra/secrets/fcm-service-account.json` and set `PUSH_PROVIDER=fcm`.
- [ ] Open the PR and paste CI results into §4.

## 8. Contract & architecture checks
- [x] Message types, fields, stream and group exactly as SAD Table 4.8. Redis key `identity:notify:{dedupe_key}` 24 h as in architecture.md §15. No new endpoint, field, state or error code. The `PermanentError`/`scrub` runtime hooks are internal plumbing.
- [x] `uv run lint-imports`: 9 kept (`worker.identity` imports only `identity.domain`, `identity.adapters`, `citypulse_common`, `worker.runtime`)
- [x] No secrets or PII in code, logs, fixtures or commits. Test numbers are fictional `+2010123456xx`. Gateway credentials are `SecretStr` and read from env, never logged.
- [x] OpenAPI unchanged (no routes)
- [x] Design System: n/a (no UI)
- [x] No AI attribution in any commit
- [x] Commits authored by `YoustinaM`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record the runtime's `PermanentError` and `Consumer.scrub` hooks in the P1-04 runtime notes | Later consumers (civic intake, emergency) can use them to dead-letter invalid input at once and to redact PII in DLQ copies | `architecture.md` §14/§15 (worker runtime notes) |
| SAD Table 4.8 still says "Twilio SMS sent" for `notify.sms` | ADR-012 replaced Twilio with SMS Gateway for Android | SAD Table 4.8 / 4.12 wording at the next doc sync |

## 10. Notes for the next task / reviewer
**Template registry (how a later phase adds a template).** Edit `backend/packages/worker/src/worker/identity/notify/templates.py`:
```python
SMS_TEMPLATES = { …, TICKET_FIXED: _texts("CityPulse: your report {ticket_ref} was fixed.", "…") }
PUSH_TEMPLATES = { …, TICKET_FIXED: PushTemplate(title=_texts("Fixed", "…"), body=_texts("…{ticket_ref}…", "…")) }
# A body chosen by a param (like KYC_REJECTED): PushTemplate(..., body_by=("param", {value: _texts(en, ar)}))
```
Put the name constant next to the producer's job names (as `identity.domain.jobs` does). Placeholders are plain `{name}` only. A missing param or unknown name → `TemplateError` (a `PermanentError`) → dead-lettered at once. `params.lang` = `en` (default) | `ar`. Every `params` value also goes into the FCM `data`, as a string.

**Provider switches** (`compose.yaml` → worker env; demo values in `compose.demo.yaml`):
| Var | Values | Needs |
|---|---|---|
| `SMS_PROVIDER` | `console` (default) / `android_gateway` | gateway: `SMS_GATEWAY_URL`, `SMS_GATEWAY_USERNAME`, `SMS_GATEWAY_PASSWORD`. Any of them empty → "sms gateway not configured" (logged once), retried, then dead-lettered |
| `PUSH_PROVIDER` | `log` (default) / `fcm` | `infra/secrets/fcm-service-account.json` with a real key (the `{}` placeholder → "fcm unavailable", logged once) |
| `APP_ENV` | `local` (default) | Only `local` prints the console OTP line |

**Reading an OTP locally.** With the defaults (`SMS_PROVIDER=console`, `APP_ENV=local`):
```bash
docker compose logs -f worker | grep "OTP for"
# OTP for +20…99: 123456
```
The stream entry is `XDEL`'d after sending, so the P2-01 `XRANGE` recipe no longer shows it. Never paste the code anywhere.

**Runtime hooks for other consumers** (`worker.runtime`):
- `raise PermanentError(...)` in a handler → dead letter on this delivery, no retries.
- `Consumer(..., scrub=fn)` where `fn(fields) -> (fields_for_dlq, delete_original)`. If it raises, the copy keeps no `data` and the original is deleted.
- Without `scrub`, dead letters are byte-for-byte as before.

**Rebase with P2-02.** P2-02 edits the same `register()`, `test_registry.py` and `test_worker_lifecycle.py`. The second to merge keeps both `registry.add_consumer(...)` lines and expects **2** consumers. P2-02's lifecycle test also writes the KYC secret files; keep those.

**DLQ inspection.** `docker compose exec worker python -m worker.dlq_cli list notify.outbound` shows metadata only. An OTP dead letter carries `params.code = "***"` and `to.phone_number = "+20…NN"`. Replaying it is harmless: it is dropped, not sent.
