# P2-01 — Completion Report

| Field | Value |
|---|---|
| Task | P2-01 — Identity onboarding API: OTP, sign-up, password reset, address + Nominatim, profile, devices, staff, Job Publisher |
| Member | Shahd Osama (`shahd-soud`) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P2-01-onboarding-api` @ `e845525` |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/26 |
| Rebased on `origin/dev` at | `7a5f512` |
| Overall status | ✅ Complete |

## 1. Summary
- **OTP request.** `POST /otp/request` issues 6-digit codes stored as Argon2id hashes, valid 300 s.
  - Limits run under a per-phone PostgreSQL advisory lock: 60 s between codes for the same phone and purpose, and at most 5 codes per phone per hour.
  - The `notify.sms` job is published **inside** the row's transaction. If Redis is down the row rolls back and the caller gets `503 SERVICE_UNAVAILABLE` (retryable).
  - `RESET` for an unknown phone stores a normal row, but its hash is of a random code that is never sent. It gets the same limits and the same status codes, and nothing is published. This is the member's change to R1, see §9.
- **Sign-up and reset.** `POST /signup` creates a CITIZEN/UNVERIFIED account and issues tokens through `SessionService.issue_tokens`. `POST /auth/password-reset` sets the new hash and revokes every refresh token.
  - Both share one OTP check order. Each try atomically reserves one of the 5 attempts before the Argon2 verify, so parallel guesses cannot exceed 5.
  - Consume is conditional, so a code cannot be used twice.
- **Address.** `GET /address/lookup` has two providers selected by `GEOCODER_PROVIDER`:
  - `fake`: fixed Cairo values.
  - `nominatim`: ADR-012 request shape, a Redis 1 req/s bucket, 2 s timeout, 1 retry, an in-process breaker, and a 7-day Redis cache.
  - `PUT /me/address` stores `home_lat`/`home_lng` + `address_details`, and `GET /me` now returns `address`.
- **Profile.**
  - Devices: `PUT /me/devices` upserts and moves a token; `DELETE /me/devices/{fcm_token}` removes only the caller's own token.
  - Staff (MANAGER): list (cursor pages), create (unusable password, VERIFIED) and patch. A manager can't change their own role or deactivate themselves. A role change or deactivation revokes the user's tokens.
- **Job Publisher.** `RedisJobPublisher` (port `Jobs`) provides `send_sms`, `send_push` and `submit_kyc` on `citypulse_common.streams.publish`. The envelope's `trace_id` is the request's `X-Request-ID`.
- **No PII in logs.**
  - The FCM token in the `DELETE` path is masked in uvicorn access lines and in the `path` field of the 500 handler's log record (a filter in `main.py`), and in the gateway access log (an nginx `map`).
  - The engine uses `hide_parameters=True`, so bound values (address text, FCM tokens, phones) never appear in a `StatementError` message or a logged traceback.

## 2. Files created / edited
All paths under `backend/packages/identity/` unless shown otherwise.

| Path | Action | What changed |
|---|---|---|
| `src/identity/domain/otp.py` | created | `OtpService` (request + verify rules, limits, check order), `OtpRepository`/`OtpPhoneSession` ports, OTP errors |
| `src/identity/domain/signup.py` | created | `SignupService.signup` / `reset_password`, audits `SIGNUP` / `PASSWORD_RESET` |
| `src/identity/domain/address.py` | created | Egypt bounds, `AddressLookup`, `ReverseGeocoder` port, `HomeAddress`, `build_home_address`, `AddressService` |
| `src/identity/domain/devices.py` | created | `DeviceToken` dataclass, `DeviceTokens` port, `DeviceService` |
| `src/identity/domain/staff.py` | created | `StaffService` (list/create/update), `StaffRepository` port, cursor, unusable hash, audits `STAFF_CREATED` / `STAFF_UPDATED` |
| `src/identity/domain/jobs.py` | created | `Jobs` port, template names, `KycKeys`/`Liveness`, `JobPublishError` |
| `src/identity/domain/ports.py` | edited | `AccountRepository` (create, set_password_hash) |
| `src/identity/domain/users.py` | edited | `NewUser` (+ `phone_verified_at`) and `PhoneAlreadyRegisteredError` moved here from the adapter (re-exported there); `clean_full_name` |
| `src/identity/adapters/otp_repository.py` | created | `SqlOtpRepository`: advisory-locked transaction, conditional `reserve_attempt` / `consume` |
| `src/identity/adapters/device_repository.py` | created | `DeviceTokenRepository` (exactly `upsert`, `delete_for_user`, `list_for_user`, `delete_token`) |
| `src/identity/adapters/job_publisher.py` | created | `RedisJobPublisher` |
| `src/identity/adapters/geocoder_nominatim.py` | created | `NominatimGeocoder`, `CircuitBreaker`, `map_nominatim` |
| `src/identity/adapters/geocoder_fake.py` | created | `FakeGeocoder` |
| `src/identity/adapters/geocode_cache.py` | created | `CachedGeocoder` (`identity:geo:rev:{lat4}:{lng4}`, 7 days, success only) |
| `src/identity/adapters/user_repository.py` | edited | `_to_user` maps the address; `set_password_hash`, `set_home_address`, `list_staff`, `get_member`, `update_member`; `create` writes `phone_verified_at` |
| `src/identity/api/onboarding.py`, `api/schemas/onboarding.py` | created | `/otp/request`, `/signup` (tag Onboarding) |
| `src/identity/api/address.py`, `api/schemas/address.py` | created | `/address/lookup`, `/me/address` (tag Address) |
| `src/identity/api/profile.py`, `api/schemas/profile.py`, `api/schemas/staff.py` | edited / created | `/me` address, `/me/devices`, `/staff` (tag Profile) |
| `src/identity/api/session.py`, `api/schemas/session.py` | edited | `/auth/password-reset` only |
| `src/identity/config.py` | edited | `nominatim_base_url` (default `https://nominatim.openstreetmap.org`), geocoder timeout/retries/breaker settings |
| `src/identity/main.py` | edited | Wiring (Redis client, httpx client, new services; new `IdentityServices` fields default `None`, `jobs` exposed for P2-02); engine `hide_parameters=True`; `DeviceTokenPathFilter` on `uvicorn.access` + `citypulse.problems` |
| `tests/conftest.py` | edited | Fakes for the new ports, `bearer` fixture; `ScanningClient` allows `phone_number` in `/staff` 2xx bodies and as a field name in 4xx `errors[]` |
| `tests/test_onboarding_api.py`, `test_address_api.py`, `test_devices_staff_api.py`, `test_geocoder_nominatim.py`, `test_job_publisher.py`, `test_no_pii_logs.py`, `test_redis_adapters.py`, `test_onboarding_repos_pg.py`, `tests/fixtures/nominatim_reverse_tahrir.json` | created | R10. The fixture is now a real recorded Nominatim response for Tahrir (30.0444, 31.2357), and the expectations match it |
| `tests/test_session_api.py` | edited | `errors[].field` expectation `body.password` → `password` (field convention) |
| `docs/api/openapi-identity.json` | regenerated | `make openapi` |
| `docs/m3/reports/P2-01_REPORT.md` | created | this report |

### Out-of-scope edits (all approved by the member before coding)
| Path | Why it was necessary |
|---|---|
| `backend/packages/identity/src/identity/domain/session.py` | Added a public `issue_tokens(user)` that wraps the private `_issue`, so sign-up issues tokens "through the existing SessionService path" (R2) |
| `backend/packages/identity/src/identity/api/deps.py` | Getters for the new services, plus `client_ip` and `validation_problem` helpers |
| `backend/packages/common/src/citypulse_common/problems.py` + `packages/common/tests/test_problems.py` | Approved in the architect review. Field convention: `errors[].field` is the bare field path; FastAPI's leading `body`/`query`/`path`/`header`/`cookie` segment is dropped and nested parts are joined with `.` (`field_path()`). A missing body keeps `body`. Tests updated in common and identity; civic and emergency had no `body.` expectations (all package tests: 502 passed) |
| `infra/nginx/nginx.conf` | `map $uri $cp_log_uri` masks `/api/identity/me/devices/<token>` in the gateway access log (the FCM token is a path segment). `nginx -t` passes, and the gateway ran healthy in the live stack |
| `frontend/web/src/shared/api/generated/openapi-identity.ts` | Regenerated with `npm run gen:api` because the web CI fails on stale generated types after the OpenAPI change (architect-approved) |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: ruff, format, mypy (137 files) clean; `mypy --strict packages/identity/src` clean (40 files, the whole service, not only the domain); `lint-imports` "9 kept, 0 broken"; identity + common 403 passed; all packages (incl. civic, emergency, worker) 502 passed; integration 19 passed |
| AC2 | ✅ | §8 route table; `docs/api/openapi-identity.json` regenerated after confirming `origin/dev` had no new commits |
| AC3 | ✅ | §4 live block: OTP 202 → code read from `XRANGE notify.outbound` → signup 201 → `GET /me` 200 CITIZEN/UNVERIFIED; same phone within 60 s → 429 `OTP_LIMIT` + `Retry-After`; 4th `/otp/request` in a minute → gateway 429 `RATE_LIMITED` problem+json |
| AC4 | ✅ | Live with `GEOCODER_PROVIDER=nominatim` and the team contact email (run by Shahd): lookup 1 → 200 القاهرة / باب اللوق / ميدان التحرير, `cache_hit=false`, 816.9 ms; lookup 2 → 200, same body, `cache_hit=true`, 0.6 ms. Stack without the email → 503 `GEOCODING_UNAVAILABLE` (§4) |
| AC5 | ✅ | §4 live block |
| AC6 | ✅ | §4 grep block |
| AC7 | ✅ | PR #26 checks (`gh pr checks 26`): backend ✅ · web ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅; report written |

## 4. Verification commands — real results
```text
$ cd backend
$ uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed!
149 files already formatted
Success: no issues found in 137 source files
Contracts: 9 kept, 0 broken.
$ uv run mypy --strict packages/identity/src
Success: no issues found in 40 source files

$ uv run pytest packages/identity/tests packages/common/tests -q
403 passed            (includes the identity PostgreSQL and Redis testcontainers tests)
$ uv run pytest packages -q        (extra: civic + emergency + worker after the field-path change)
502 passed

$ uv run pytest tests/integration -q
19 passed

$ cd .. && make openapi && git diff --stat docs/api
wrote docs/api/openapi-identity.json / openapi-civic.json / openapi-emergency.json
 docs/api/openapi-identity.json | 1517 ++++++++++++++++++++++++++++++++++++++--
 1 file changed, 1447 insertions(+), 70 deletions(-)

$ docker compose up -d --build identity gateway && SMOKE_STRICT=1 make smoke
(run under COMPOSE_PROJECT_NAME=citypulse-p201, see §5 #1; full stack up; rerun on the final tree after the architect-review commits; all images rebuilt;
 live spot check: POST /otp/request purpose=LOGIN → 422 errors[].field = ['purpose'])
containers: civic, emergency, gateway, identity, minio, postgres, redis, worker healthy; all jobs exited 0
GET /healthz -> 200 · /api/{identity,civic,emergency}/openapi.json -> 200 · jwks -> 200
web console 200 · /api/nope -> 404 · /api/emergency/nope -> 404 · worker started
smoke: done
```

Live AC3 (fake geocoder; phones are test numbers, codes masked):
```text
otp_request_1: 202
code_read_from_stream: ******          (XRANGE notify.outbound via redis-cli --json)
signup: 201
me: (200, 'CITIZEN', 'UNVERIFIED', None)
otp_new_phone_2nd_in_minute: 202
otp_same_phone_within_60s: (429, 'OTP_LIMIT', '60')          # Retry-After 60
gateway_4th_in_minute: (429, 'RATE_LIMITED', 'application/problem+json')
lookup (fake): 200 {'governorate': 'القاهرة', 'district': 'قصر النيل', 'street': 'ميدان التحرير'}
put_address: 200 · me_has_address: True · device_put: 204 · device_delete: 204
```

Live AC5:
```text
citizen_login: 200                       (seeded citizen +20********09)
otp_reset: 202
password_reset: 204
old_refresh: (401, 'TOKEN_REVOKED')
login_new_password: 200
staff_create: (201, 'WORKER', True)      (manager +20********01 creates +20********66)
worker_login_before_reset: 401           (unusable hash)
worker_otp_reset: 202
worker_password_reset: 204
worker_login: (200, 'WORKER')
staff_list: (200, 2, True)               (role=WORKER, limit=2 → next_cursor set)
reset_unknown_phone: 202                 (no SMS published)
```

Live AC4 (no contact email):
```text
$ GEOCODER_PROVIDER=nominatim NOMINATIM_CONTACT_EMAIL= docker compose up -d --no-deps identity
provider=nominatim
GET /address/lookup?lat=30.0444&lng=31.2357 → 503 GEOCODING_UNAVAILABLE retryable= True Retry-After= 30
identity log: {"msg": "reverse geocode", "provider": "nominatim", "cache_hit": false, "latency_ms": 3.5, "outcome": "unavailable"}
(no request left the container: no email → never called)
```

Live AC4 with the team contact email (run by Shahd; the email and `.env` contents are not reproduced):
```text
GEOCODER_PROVIDER=nominatim            (printenv in the identity container)
citizen +20********10
lookup 1: 200 {"governorate":"القاهرة","district":"باب اللوق","street":"ميدان التحرير"}
lookup 2: 200, same body
log: provider=nominatim cache_hit=false latency_ms=816.9 outcome=ok
log: provider=nominatim cache_hit=true  latency_ms=0.6   outcome=ok
```

Recorded response check: in the real answer the `address` object has no `city_district`; the district is under `suburb` (باب اللوق), which R4's order `city_district|suburb|city|town` already picks. No mapping change was needed.

Live AC6 (`docker compose logs identity gateway` after AC3–AC5):
```text
$ docker compose logs --no-color identity gateway > logs.txt   (127 lines, after AC3–AC5)
phones (01…/+201…/201…): 0
jwt eyJ: 0
passwords (Live-pass|Reset-pass|Worker-pass|CityPulse-dev): 0
fcm token: 0
otp codes in stream: 4 | found in logs: 0
devices path lines:
      2 DELETE /api/identity/me/devices/[REDACTED]      (one gateway line, one uvicorn line)
      2 PUT /api/identity/me/devices
```

**PR CI** (`gh pr checks 26` at `e845525`, all finished): backend ✅ · web ✅ · agent-docs ✅ · protected-docs ✅ · no-ai-attribution ✅. The web check failed on the first push; see §5 #9.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `docker compose up` failed: MinIO bind source `…/CityPulse-g2/infra/secrets/…` missing, then `password authentication failed` in `migrate-identity` | The `citypulse` compose project's containers and volumes were created from another checkout (`CityPulse-g2`) with different generated passwords | Wiping the shared volumes would delete that checkout's data, so they were left alone. The `citypulse` containers were **stopped** (not removed); MinIO, gateway, postgres and redis were recreated from this checkout before that, and the volumes were not touched. The live checks ran under `COMPOSE_PROJECT_NAME=citypulse-p201` with its own volumes |
| 2 | The no-PII log test failed on a `httpx` record with the FCM token | The TestClient (the caller) logs request URLs | The test ignores `httpx*` records, because they are not service logs. The service path is covered by `DeviceTokenPathFilter` (unit test) and the nginx `map` |
| 3 | Access tokens issued after the fake clock moved ahead were rejected | PyJWT checks `iat` against the wall clock | Tests issue tokens before they advance the clock |
| 4 | Live AC5's first run got 429 on `/otp/request` | The gateway's 3 req/min bucket was still drained from AC3 | Reran after a minute. This is the AC3 limit working as designed |
| 5 | Review found two error-path leaks the success-path tests missed: (a) the 500 handler logs `path`, which held the FCM token; (b) SQLAlchemy errors print bound parameters | The filter sat only on `uvicorn.access`; the engine showed parameters by default | (a) The filter also rewrites `record.path` and is attached to `citypulse.problems`. (b) `hide_parameters=True`, confirmed in the SQLAlchemy docs. New test `test_unhandled_error_on_device_path_logs_no_token` forces a 500, and a mutation check showed it fails without the fix |
| 6 | The first no-PII flow test inspected 0 service records, so it proved nothing | With fakes, the service logged nothing on those paths | The flow test now routes the lookup through the real `CachedGeocoder` (which logs provider, cache hit and latency) and asserts those records exist |
| 7 | AC4 live Nominatim lookup not run, and the fixture was hand-written (was §6 #1) | No team contact email was configured on the agent's run | Shahd ran AC4 live (§4) and recorded the real Tahrir response as the fixture. `test_geocoder_nominatim.py` now expects القاهرة / باب اللوق / ميدان التحرير; the mapping rules are unchanged |
| 8 | Field paths in `errors[]` differed by origin (was §6 #2) | Pydantic errors used `body.<field>`, domain errors the bare name | Architect decision: bare field path. `citypulse_common.problems.field_path()` drops the location segment; tests in common and identity updated |
| 9 | Web CI failed on the first push | The generated identity API types were stale after `make openapi` | Ran `npm run gen:api` in `frontend/web` and committed it; lint, typecheck, tests and build pass |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | FCM token in the `DELETE` path | Masked in the uvicorn access log and the nginx access log by this PR. Any other proxy, e.g. the Cloudflare tunnel, would still see it | The SAD path is fixed; acceptable for M3 |
| 2 | Error-path timing | `SIGNUP` for a registered phone returns 409 before any hashing (the contract requires the 409). The `RESET` paths for known and unknown phones both run one Argon2 hash, one locked insert and the limit queries; only the `XADD` differs | None needed |
| 3 | Wrong-code counting | Each try reserves an attempt **before** the verify. So `attempt_count` counts tries, including the successful one, and 4 wrong codes plus a right one still succeeds. 5 wrong codes → the 5th returns 429 `OTP_ATTEMPTS_EXCEEDED`, and so does every later try | Documented in `domain/otp.py`; flag if the architect wants "wrong only" counting (it is race-unsafe) |
| 4 | problem+json `instance` echoes the request path | On `/me/devices/{fcm_token}` errors (401, 500) the body's `instance` contains the token. It goes back only to the caller who sent it; it is not a log, and R9 names `detail` only | `citypulse_common.problems` (out of scope) could mask path segments in `instance`; architect decides |

## 7. Manual human steps needed
- [ ] The old citypulse stack was removed. Drop the check stack with `docker compose -p citypulse-p201 down -v`.
- [ ] Open the PR, then paste the CI checks into §4.

## 8. Contract & architecture checks
- [x] Endpoints, fields and error codes match SAD Table 4.3 + architecture §15 (codes are SAD codes or shared D-M3-14 codes):

| Route | Roles | Success | Errors |
|---|---|---|---|
| `POST /otp/request` | public | 202 `{otp_id, expires_in: 300, resend_after: 60}` | 409 `PHONE_ALREADY_REGISTERED`, 422 `VALIDATION_FAILED` (incl. `purpose=LOGIN`, bad phone), 429 `OTP_LIMIT` (+`Retry-After`), 503 `SERVICE_UNAVAILABLE` |
| `POST /signup` | public | 201 `{user, access_token, refresh_token}` | 422 `OTP_INVALID`, 410 `OTP_EXPIRED`, 429 `OTP_ATTEMPTS_EXCEEDED`, 422 `VALIDATION_FAILED`, 409 `PHONE_ALREADY_REGISTERED` |
| `POST /auth/password-reset` | public | 204 | 422 `OTP_INVALID`, 410 `OTP_EXPIRED`, 429 `OTP_ATTEMPTS_EXCEEDED`, 422 `VALIDATION_FAILED` |
| `GET /address/lookup?lat&lng` | CITIZEN | 200 `{governorate, district, street}` | 401, 403 `AUTH_ROLE_FORBIDDEN`, 422 `VALIDATION_FAILED`, 503 `GEOCODING_UNAVAILABLE` (retryable, `Retry-After: 30`) |
| `PUT /me/address` | CITIZEN | 200 `{address}` | 401, 403, 404 `NOT_FOUND`, 422 `VALIDATION_FAILED` |
| `GET /me` | any | 200 `{id, full_name, role, kyc_status, address}` | 401, 404 |
| `PUT /me/devices` | any | 204 | 401, 422 |
| `DELETE /me/devices/{fcm_token}` | any | 204 | 401 |
| `GET /staff?role&limit&cursor` | MANAGER | 200 `{items, next_cursor}` | 401, 403, 422 |
| `POST /staff` | MANAGER | 201 `{user}` | 401, 403, 409 `PHONE_ALREADY_REGISTERED`, 422 |
| `PATCH /staff/{user_id}` | MANAGER | 200 `{user}` | 401, 403, 404 `NOT_FOUND`, 422 `VALIDATION_FAILED` (self-change) |

- [x] `uv run lint-imports`: 9 kept.
- [x] No secrets or PII in code, logs, fixtures or commits. The phones in tests are fictional `+2010000000xx` / `+2015…` numbers; the fixture holds a public landmark only.
- [x] OpenAPI export updated (`docs/api/openapi-identity.json`).
- [n/a] Design System (no UI).
- [x] No AI attribution in any commit.
- [x] Commits authored by `shahd-soud`.

## 9. Proposed design changes (for the architect → ADR / architecture §15)
| Proposal | Reason | Affected docs |
|---|---|---|
| **R1 change (decided by the member):** `RESET` for an unknown phone **stores a normal `otp_attempts` row** (purpose RESET, Argon2 hash of a random code that is never sent) and applies the same 60 s / 5-per-hour limits; no `notify.sms`; same 202. `/auth/password-reset` with that `otp_id` → 422 `OTP_INVALID` | Without a row, the limits never fire for unknown phones, so a 2nd request within 60 s (429 vs 202) would reveal which numbers are registered. The row closes that gap with no new Redis key | architecture.md §15 "OTP" paragraph ("RESET for an unknown phone returns the same 202 shape and sends nothing" → add "stores a row and applies the same limits") |
| OTP attempts are reserved before verification (try-counting) | Atomic reservation is the only race-safe way to cap parallel guesses at 5 | architecture.md §15 |
| ~~One convention for `errors[].field`~~ **Decided** (architect review): bare field path, no location prefix, nested parts joined with `.` (e.g. `password`, `home.lat`). Implemented in `citypulse_common.problems` in this PR | Records the decision | SAD §4.7 / CLAUDE.md §5 (`errors: [{field, code, message}]` note) |
| Staff `{user}` in `POST`/`PATCH /staff` = the staff item shape `{id, full_name, phone_number, role, is_active, created_at}` | Table 4.3 leaves the body unnamed; the manager needs the number | SAD Table 4.3 note |

## 10. Notes for the next task / reviewer (P2-02, P2-03, P2-04)

**`Jobs` port** (`identity.domain.jobs`; the adapter is `identity.adapters.job_publisher.RedisJobPublisher`, exposed as `IdentityServices.jobs`). All methods are keyword-only and return the stream entry id. They raise `JobPublishError` when Redis is down.
```python
async def send_sms(*, template: str, params: Mapping[str, Any], dedupe_key: str,
                   phone_number: str | None = None, user_id: UUID | None = None) -> str  # exactly one recipient
async def send_push(*, user_id: UUID, template: str, params: Mapping[str, Any],
                    deep_link: str | None = None, dedupe_key: str) -> str
async def submit_kyc(*, kyc_record_id: UUID, user_id: UUID,
                     keys: KycKeys,          # {"id_front", "id_back", "selfie"} object keys
                     liveness: Liveness,     # {"challenge": "BLINK", "completed_at": "<ISO Z>"}
                     submitted_at: datetime) -> str   # → kyc.verify, type kyc.submitted v1
```
`notify.sms` data: `{"to": {"phone_number": "+20…"} | {"user_id": "…"}, "template", "params", "dedupe_key"}`. `notify.push` data: `{"user_id", "template", "params", "deep_link", "dedupe_key"}`. Every envelope has `producer = identity` and `trace_id` = the request's `X-Request-ID`. Templates in `identity.domain.jobs`: `OTP_SIGNUP`, `OTP_RESET` (params `code`, `expires_in_min`), `KYC_VERIFIED`, `KYC_REJECTED` (param `rejection_code`).

**`DeviceTokenRepository`** (`identity.adapters.device_repository`, constructor `DeviceTokenRepository(async_sessionmaker)`):
- `upsert(user_id, fcm_token, platform) -> None`
- `delete_for_user(user_id, fcm_token) -> None`
- `list_for_user(user_id) -> list[DeviceToken]`
- `delete_token(fcm_token) -> None`

`DeviceToken` (`identity.domain.devices`) is `{fcm_token: str, platform: "ANDROID"|"IOS"}`, and `fcm_token` is kept out of `repr`.

**Wiring for P2-02:** add your services as new defaulted fields of `IdentityServices` in `main.py`, and include your router next to `onboarding.router` (the same `Onboarding` tag). `jobs` and the Redis client are already built in `build_services`.

**Example JSON** (phones masked; `+20********99` is a test number):
```jsonc
// POST /api/identity/otp/request
{"phone_number": "01*******99", "purpose": "SIGNUP"}            // or "RESET"
// 202
{"otp_id": "0d3c…", "expires_in": 300, "resend_after": 60}
// 429 OTP_LIMIT (Retry-After: 42) · 409 PHONE_ALREADY_REGISTERED · 503 SERVICE_UNAVAILABLE (retryable)

// POST /api/identity/signup
{"otp_id": "0d3c…", "code": "123456", "full_name": "Nour Citizen", "phone_number": "01*******99", "password": "Live-pass-2026"}
// 201
{"user": {"id": "9d1a…", "full_name": "Nour Citizen", "role": "CITIZEN", "kyc_status": "UNVERIFIED"},
 "access_token": "<JWT>", "refresh_token": "<opaque>"}

// POST /api/identity/auth/password-reset
{"otp_id": "5e7f…", "code": "123456", "new_password": "Reset-pass-2026"}   // → 204

// GET /api/identity/address/lookup?lat=30.0444&lng=31.2357   (CITIZEN)
{"governorate": "القاهرة", "district": "قصر النيل", "street": "ميدان التحرير"}
// 503 {"code": "GEOCODING_UNAVAILABLE", "retryable": true, …} + Retry-After: 30 → show manual fields

// PUT /api/identity/me/address   (CITIZEN) → 200 {"address": <same object>}; GET /me returns it as "address"
{"home": {"lat": 30.0444, "lng": 31.2357}, "governorate": "Cairo", "district": "Qasr El Nil",
 "street": "Tahrir Square", "building": "12", "floor": "3", "apartment": null}

// PUT /api/identity/me/devices   (any role) → 204
{"fcm_token": "<FCM token>", "platform": "ANDROID"}
// DELETE /api/identity/me/devices/<FCM token> → 204 (idempotent)

// GET /api/identity/staff?role=WORKER&limit=20&cursor=…   (MANAGER)
{"items": [{"id": "…", "full_name": "Wael Worker", "phone_number": "+20********66", "role": "WORKER",
            "is_active": true, "created_at": "2026-12-06T08:50:00Z"}], "next_cursor": null}
// POST /api/identity/staff  {"full_name": "Wael Worker", "phone_number": "01*******66", "role": "WORKER"} → 201 {"user": <item>}
// PATCH /api/identity/staff/{user_id}  {"role": "DISPATCHER", "is_active": false} → 200 {"user": <item>}
```

**Reading an OTP locally** (only until P2-03 consumes and `XDEL`s it):
```bash
docker compose exec -T redis sh -c 'REDISCLI_AUTH=$(cat /run/secrets/redis_password) redis-cli XRANGE notify.outbound - + COUNT 5'
```
The code is in `data.params.code`; match `data.dedupe_key` to the `otp_id`. Never paste it anywhere.

**Mobile (P2-04):**
- A RESET for a number with no account still answers 202. The later reset gives 422 `OTP_INVALID`; show "wrong code" for that.
- Show "resend" after `resend_after` seconds, and honour `Retry-After` on `OTP_LIMIT`.
- `GEOCODING_UNAVAILABLE` → manual address fields.
