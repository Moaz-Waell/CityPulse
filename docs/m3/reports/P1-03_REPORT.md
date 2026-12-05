# P1-03 — Completion Report

| Field | Value |
|---|---|
| Task | P1-03 — Identity session (login, refresh rotation, logout, JWKS, RS256), shared JWT guard, staff/demo user CLI + `seed-identity`, web login & role-based console shell |
| Member | zeyadx911 |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P1-03-session-auth` @ `fc0489f` (code) + this report commit |
| PR | not opened yet (per instructions) |
| Rebased on `origin/dev` at | `39c3870` (`origin/dev` unchanged since the branch was created; rebase is a no-op) |
| Overall status | ⚠️ Complete with open issues — all local verification green; PR CI not run yet (no PR, by instruction) |

## 1. Summary
- **`citypulse_common.auth`**: RS256-only `verify_access_token` (required claims `exp iat sub iss aud role kyc_status phone`, 30 s leeway), `JwksCache` (background fetch with exponential back-off, unknown-`kid` refetch at most once per 60 s, keeps last good keys when Identity is down), `StaticKeySource`, FastAPI dependencies `current_principal`, `require_roles`, `require_kyc_verified`, all with the D-M3-18 problem codes. Civic and emergency start the cache with one line (`lifespan=jwks_lifespan()`).
- **Identity session** (SAD Table 4.3): `POST /auth/login`, `POST /auth/refresh` (atomic rotation; reuse of a revoked token revokes every refresh token of the user → 401 `TOKEN_REVOKED`), `POST /auth/logout` (204, idempotent), `GET /.well-known/jwks.json` (current + optional previous key, `kid` = RFC 7638 thumbprint), `GET /me`. Argon2id passwords, dummy verify for unknown phones (no timing oracle), audit rows with masked phones only.
- **CLI + seed**: `python -m identity.cli seed-users | create-staff`; new default-profile compose job `seed-identity` upserts the 10 seed users by fixed id on every `up`; `make seed` runs it too.
- **Web console**: `/login` (phone + password), access token in memory, refresh token in `sessionStorage`, single-flight refresh on 401 then one retry, session restore after reload, `RequireRole` on every console route, `/use-mobile-app` for CITIZEN/WORKER, role-filtered top bar with user name and sign out, problem `code` → plain-language i18n messages (en + ar).
- Tests: backend 332 passed (common + identity + civic + emergency, incl. testcontainer PostgreSQL); web 240 passed.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `backend/packages/common/src/citypulse_common/auth/{__init__,verify,jwks,deps}.py` | created / edited | Shared verifier, JWKS cache, FastAPI dependencies (R1) |
| `backend/packages/common/tests/test_auth_{verify,jwks,deps}.py` | created | R6 common tests (respx for JWKS) |
| `backend/packages/identity/src/identity/domain/{users,passwords,ports,session}.py` | created | User entity, phone normalise/mask, password policy, ports, `SessionService` |
| `backend/packages/identity/src/identity/adapters/{token_signer,password_hasher,user_repository,audit_log}.py` | created | RS256 signer (+ previous key), argon2id, SQL repos (conditional `UPDATE … RETURNING` rotation), audit log |
| `backend/packages/identity/src/identity/api/{session,profile}.py`, `api/schemas/{__init__,session,profile}.py` | created | Controllers tags `Session`, `Profile` + DTOs |
| `backend/packages/identity/src/identity/api/deps.py` | created | `Sessions` dependency (see out-of-scope table) |
| `backend/packages/identity/src/identity/{main,config}.py` | edited | Composition root (signer, engine, adapters, key source), settings for keys/argon2/seed password |
| `backend/packages/identity/src/identity/cli.py` | created | `seed-users`, `create-staff` |
| `backend/packages/identity/tests/{conftest,test_passwords_phone,test_token_signer,test_domain_session,test_session_api,test_repository_pg,test_cli_seed,test_password_hasher}.py` | created | R6 identity tests |
| `backend/packages/identity/pyproject.toml`, `backend/uv.lock` | edited | `argon2-cffi` (lock adds only `argon2-cffi` 25.1.0 + `argon2-cffi-bindings` 26.2.0) |
| `backend/packages/{civic,emergency}/src/*/main.py` | edited | One line: `lifespan=jwks_lifespan()` |
| `docs/api/openapi-identity.json` | regenerated | New Session/Profile routes |
| `compose.yaml` | edited | `seed-identity` job; `JWKS_URL` on civic + emergency |
| `Makefile` | edited | `seed` target also runs `seed-identity` |
| `frontend/web/src/shared/api/{base,http}.ts`, `http.test.ts` | created / edited | API base helper; bearer + 401 → refresh once → retry |
| `frontend/web/src/shared/auth/{session,refresh,authApi,roles,RequireRole}.ts(x)` + tests | created / edited | Session store, single-flight refresh, restore/logout, role→home + page permissions, guard |
| `frontend/web/src/features/auth-login/{api/login,model/useLogin,model/problemMessage,ui/LoginForm,index}.ts(x)` | created / edited | Login feature |
| `frontend/web/src/pages/{LoginPage,UseMobileAppPage}.tsx` | edited / created | Pages |
| `frontend/web/src/app/{router.tsx,router.test.tsx,layouts/ConsoleLayout.tsx}` | edited / created | Guards per route, role home redirect, session bootstrap, role-filtered shell |
| `frontend/web/src/shared/api/generated/openapi-identity.ts` | regenerated | `npm run gen:api` |
| `docs/m3/reports/P1-03_REPORT.md`, `docs/m3/reports/assets/P1-03-*.png` | created | This report + 7 screenshots |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `backend/packages/common/pyproject.toml` | **Approved by member.** `pyjwt[crypto]` and `httpx` are now direct dependencies of `citypulse_common.auth` (they were only transitive before) |
| `frontend/web/src/shared/i18n/en.json`, `ar.json` | **Approved by member.** New `auth.*` and `pages.useMobileApp.*` keys; removed `pages.login.pending`. Key sets identical (`i18n.test.ts` passes) |
| `backend/packages/civic/tests/test_auth_guard.py`, `backend/packages/emergency/tests/test_auth_guard.py` | **Approved by member.** R6 requires the civic/emergency `require_roles("MANAGER")` → 403 test; the fence only listed identity/common tests |
| `backend/packages/identity/src/identity/api/deps.py` | Not explicitly listed (fence lists `api/{session,profile}.py` + `api/schemas/`). 28-line FastAPI dependency that fetches the `SessionService` from `app.state`, shared by both controllers so neither imports the other. Same package and layer as the listed files; flagged here for transparency |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | Fresh volumes (`citypulse_pgdata` created 2026-12-05T15:51:19Z by this `up`). `seed-identity` → `Exited (0)`, log `seed-users: 10 users upserted (CITIZEN 2, DISPATCHER 2, WORKER 5, MANAGER 1)`. Login curl → `HTTP 200` with both tokens (§4) |
| AC2 | ✅ | `/me` with token → 200 `{id, full_name, role, kyc_status, address: null}`; without → `401`, `www-authenticate: Bearer`, `code: AUTH_REQUIRED` (§4) |
| AC3 | ✅ | Curl: refresh R1→R2 200; reuse R1 → 401 `TOKEN_REVOKED`; R2 afterwards → 401 `TOKEN_REVOKED` (whole family revoked); unknown → 401 `TOKEN_INVALID`. Tests `test_session_api.py::test_reused_refresh_token_is_token_revoked_and_revokes_all`, `test_repository_pg.py::test_login_refresh_reuse_against_postgres` |
| AC4 | ✅ | JWKS: 1 key `{kty, n, e, kid, alg: RS256, use: sig}`, `cache-control: public, max-age=300`. civic + emergency log `"JWKS loaded"` with `kids` only. Emergency started before Identity and logged 4× `JWKS fetch failed` (`ConnectError`) then `JWKS loaded` — back-off works live |
| AC5 | ✅ | Screenshots `docs/m3/reports/assets/P1-03-{login,login-invalid,manager-civic,manager-reload-triage,logout,dispatcher,citizen-use-mobile-app}.png`. Manager → `/civic`; manager opening `/dispatcher` → redirected to `/civic`; full page load on `/triage` keeps the session (`sessionStorage` has the refresh token, `localStorage` empty); sign out → `/login` and the refresh token is gone; dispatcher → `/dispatcher` (dark, nav = Live SOS only); citizen → `/use-mobile-app` |
| AC6 | ⚠️ | `lint-imports` 9 kept, 0 broken; `export_openapi.py --check` passes; web lint/typecheck/test/build pass. **PR CI not run** — no PR opened, by instruction |
| AC7 | ✅ | All §5 commands run, outputs below; report written |

## 4. Verification commands — real results
```text
$ cd backend && uv sync --all-packages
Resolved 129 packages in 8ms
Checked 118 packages in 62ms

$ uv run ruff check . && uv run ruff format --check . && uv run mypy packages scripts && uv run lint-imports
All checks passed!
124 files already formatted
Success: no issues found in 113 source files
Contracts: 9 kept, 0 broken.

$ uv run mypy --strict -p citypulse_common -p identity.domain
Success: no issues found in 20 source files

$ uv run pytest -q packages/common packages/identity packages/civic packages/emergency
332 passed in 85.14s (0:01:25)

$ uv run python scripts/export_openapi.py --check
OpenAPI files up to date: identity, civic, emergency

$ cd ../frontend/web && npm ci && npm run gen:api && npm run lint && npm run typecheck && npm test -- --run && npm run build
found 0 vulnerabilities
gen:api: wrote src/shared/api/generated/openapi-{civic,emergency,identity}.ts   (no content change vs. commit)
> eslint . --max-warnings 0          (clean)
> tsc -b --noEmit                    (clean)
 Test Files  23 passed (23)
      Tests  240 passed (240)
✓ built in 2.48s                     (pre-existing >500 kB chunk warning, MapLibre)

$ docker compose up -d --build && docker compose ps -a
exit=0
civic running healthy · emergency running healthy · gateway running healthy · identity running healthy
minio running healthy · postgres running healthy · redis running healthy · worker running healthy
migrate-civic / migrate-emergency / migrate-identity / minio-init / seed / seed-identity: Exited (0)

$ docker compose logs seed-identity
seed-users: 10 users upserted (CITIZEN 2, DISPATCHER 2, WORKER 5, MANAGER 1)

$ curl -s localhost:8080/api/identity/.well-known/jwks.json      (n truncated here)
{"keys":[{"kty":"RSA","n":"u7Nnndzx7x44MiI_…","e":"AQAB","kid":"yZ656UdTlQx6wkZPFMFXf699vJIW3QD8df_AeUgIivQ","alg":"RS256","use":"sig"}]}
HTTP/1.1 200 OK · cache-control: public, max-age=300

$ curl -s -o /dev/null -w '%{http_code}\n' localhost:8080/api/identity/me
401        (body: problem+json code AUTH_REQUIRED, header www-authenticate: Bearer)

$ SMOKE_STRICT=1 bash infra/scripts/smoke.sh
… GET /api/identity/.well-known/jwks.json -> 200 … smoke: done      exit=0, 0 "fail"/"error" lines
```

**AC1 / AC3 curl run** (tokens truncated to 12 chars here; full values never written to disk or logs):
```text
--- login (+201000000001 / CityPulse-dev-2026)
{"access_token":"eyJhbGciOiJS…","refresh_token":"asrLINZ3eJst…","expires_in":900,"user":{"id":"7c1a0000-0000-4000-8000-000000000001","full_name":"Mona Manager","role":"MANAGER","kyc_status":"VERIFIED"}}
HTTP 200
--- wrong password            → HTTP 401 code INVALID_CREDENTIALS
--- unknown phone +2010999…   → HTTP 401 code INVALID_CREDENTIALS (identical body except trace_id)
--- GET /me with token
{"id":"7c1a0000-0000-4000-8000-000000000001","full_name":"Mona Manager","role":"MANAGER","kyc_status":"VERIFIED","address":null}
HTTP 200
--- refresh #1 (R1 → R2)
{"access_token":"eyJhbGciOiJS…","refresh_token":"FTRqrHRMeYdF…"}
HTTP 200
--- reuse R1
{"type":"https://citypulse.local/problems/token-revoked","title":"Session revoked","status":401,"detail":"This refresh token was already used. Sign in again.","instance":"/api/identity/auth/refresh","code":"TOKEN_REVOKED","trace_id":"fcdac1f6…","retryable":false}
HTTP 401
--- R2 after reuse (family revoked) → HTTP 401 code TOKEN_REVOKED
--- unknown refresh token          → HTTP 401 code TOKEN_INVALID
--- responses containing phone_number|password_hash: 0
--- identity/civic/emergency/gateway/seed-identity logs matching full phone, seed password, JWT or password_hash: 0
--- identity_db.audit_log: LOGIN_FAILED 2 · LOGIN_SUCCEEDED 1 · REFRESH_TOKEN_REUSED 2
```

**Secrets / attribution checks**
```text
$ git check-ignore -v infra/secrets/jwt_private.pem infra/secrets/jwt_public.pem infra/secrets/postgres_admin_password infra/secrets/aes_key
.gitignore:11:*.pem  … jwt_private.pem / jwt_public.pem
.gitignore:5:infra/secrets/*  … postgres_admin_password / aes_key
$ git log origin/dev..HEAD --name-only | grep -E "infra/secrets|\.pem$|\.env$"   → none
$ git log origin/dev..HEAD --format=%B | grep -iE "^co-authored-by:|generated with|claude-session|https?://|🤖|anthropic|claude"   → none
authors/committers: zeyadx911 only
```

**PR CI:** not available — PR not opened (member's instruction). To be pasted after the PR is opened.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Identity test helpers imported via `from conftest import …` failed | pytest runs with `--import-mode=importlib`, `conftest` is not importable as a module | Fixtures only; tests use `World = Any` aliases and local constants |
| 2 | Tokens from the fake clock expired immediately against PyJWT's wall-clock `exp` check | `FakeClock` used a fixed 2026 date | `FakeClock` starts at `datetime.now(UTC)` |
| 3 | Router tests flaky: location changed before the shell rendered | React Router updates `state.location` before the lazy re-render | `findBy*` queries; ran 3× green |
| 4 | Four generated files showed as modified after export / `gen:api` | Windows `core.autocrlf` (LF → CRLF), not content | Proved with `git diff --ignore-cr-at-eol --quiet` (no change), restored |
| 5 | `npm ci` failed with `EPERM` unlinking `lightningcss…node` | The Vite dev server used for screenshots survived its shell (orphan PID still on :5173) | Killed only that PID, re-ran the full chain green |
| 6 | Docker engine not running at first `compose up` | Docker Desktop was stopped | Started Docker Desktop |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | PR CI not run | AC6 "PR CI green" unverified | Member opens the PR, pastes `backend · web · agent-docs · protected-docs · no-ai-attribution` here |
| 2 | Disabled account + **wrong** password → 401 `INVALID_CREDENTIALS`, not 403 | Deliberate: `ACCOUNT_DISABLED` is only revealed after the password matches, so the account state does not leak to someone guessing | Architect confirms; SAD Table 4.3 does not say which check comes first |
| 3 | No rate limit on `/auth/login` | Brute force only slowed by argon2 cost | Gateway `limit_req` on `/api/identity/auth/` (Nginx task) |
| 4 | `JWT_PUBLIC_PREVIOUS_SECRET` is wired and tested but no secret is mounted in compose | JWKS serves 1 key in M3 (as the task says) | Rotation runbook when needed (see §9) |
| 5 | `GET /favicon.ico` 404 in the web console | Cosmetic console error, pre-existing | Add a favicon in a web task |
| 6 | Playwright MCP writes `.playwright-mcp/` to the repo root and it is not gitignored | Risk of committing snapshots | Deleted locally; propose a `.gitignore` line (§9) |

## 7. Manual human steps needed
- [ ] Open the PR from `feat/P1-03-session-auth` to `dev` and paste the CI results into §4.
- [ ] Optional: set `SEED_USER_PASSWORD` in your local `.env`; it must not be the default when `APP_ENV != local` (`seed-identity` exits 1 otherwise).

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Table 4.3 and D-M3-18 (`INVALID_CREDENTIALS`, `ACCOUNT_DISABLED`, `AUTH_REQUIRED`, `TOKEN_INVALID`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`, `AUTH_ROLE_FORBIDDEN`, `KYC_REQUIRED`). Difference noted in §6 #2.
- [x] `uv run lint-imports` 9 kept / eslint boundaries pass
- [x] No secrets or PII in code, logs, fixtures, or commits (scans in §4; `phone` is `repr=False`, audit stores masked phone `+20********01`)
- [x] OpenAPI export updated (`docs/api/openapi-identity.json`), `--check` passes
- [x] Design System tokens only (design-system guard test passes; no raw hex / arbitrary values)
- [x] No AI attribution in any commit
- [x] Commits authored by zeyadx911

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| **Record the web refresh-token storage choice (sessionStorage).** Trade-offs: (a) **XSS exposure** — any script running in the console's origin can read `sessionStorage` and steal the refresh token (30-day lifetime, rotating). Mitigations in place: rotation + reuse-revokes-all (a stolen token used after the real tab refreshes kills every session and shows `TOKEN_REVOKED`), access token only in memory, React escaping, no `dangerouslySetInnerHTML`, no third-party scripts. A CSP header at the gateway would further reduce risk. (b) **One login per tab** — `sessionStorage` is per tab, so a new tab or a closed tab needs a new sign-in; reload keeps the session. Accepted for a dispatcher/manager console used on a shared workstation. (c) **Why not an httpOnly cookie:** it would hide the token from JS, but SAD Table 4.3 defines `refresh_token` in the JSON body of `/auth/login` and `/auth/refresh` and the mobile app relies on that; a cookie needs a `Set-Cookie` variant, CSRF protection and `SameSite`/path rules on `/auth/refresh` — an API contract change → ADR | XSS vs. usability vs. contract stability | SAD §4 Table 4.3, architecture.md (web security), ADR-008 |
| Previous-key config is named **`JWT_PUBLIC_PREVIOUS_SECRET`** (a secret *name* under `/run/secrets`, as the task text says) rather than the `JWT_PREVIOUS_PUBLIC_KEY_PATH` suggested in the go-message. Rotation runbook: mount the old public key as a compose secret, set `JWT_PUBLIC_PREVIOUS_SECRET=<name>`, swap `jwt_private`/`jwt_public`, restart identity; services pick up the new `kid` on first sight (≤ 60 s refetch); remove the old key after 15 min (access TTL) | Same mechanism as the other key files; no file paths in config | ADR-008, `.env.example` (future) |
| Add `.playwright-mcp/` to `.gitignore` | Browser tooling writes snapshots/logs (may include page text) into the repo root | `.gitignore` (outside this task's fence) |
| Add a gateway rate limit for `/api/identity/auth/*` and a CSP header for the console | Brute-force + XSS hardening (see first row) | Nginx config, SAD QA security scenario |

## 10. Notes for the next task / reviewer (P1-05 mobile login, Phase 2)

**Login** — `POST /api/identity/auth/login`
```json
// request (phone accepted as 01xxxxxxxxx or +201xxxxxxxxx; normalised to E.164)
{"phone_number": "01000000001", "password": "CityPulse-dev-2026"}
// 200
{"access_token": "<RS256 JWT, 900 s>", "refresh_token": "<43-char url-safe>", "expires_in": 900,
 "user": {"id": "7c1a0000-0000-4000-8000-000000000001", "full_name": "Mona Manager", "role": "MANAGER", "kyc_status": "VERIFIED"}}
// 401 INVALID_CREDENTIALS (unknown phone or wrong password, same body) · 403 ACCOUNT_DISABLED · 422 VALIDATION_FAILED
```
**Refresh** — `POST /api/identity/auth/refresh` `{"refresh_token": "…"}` → 200 `{"access_token": "…", "refresh_token": "…"}` (always store the **new** refresh token; the old one is now revoked). Errors: 401 `TOKEN_REVOKED` (reused → every session of the user ended; send to login), 401 `TOKEN_EXPIRED`, 401 `TOKEN_INVALID`, 403 `ACCOUNT_DISABLED`. Clients must make refresh **single-flight** (parallel refreshes with the same token trigger reuse detection) — see `frontend/web/src/shared/auth/refresh.ts`.
**Logout** — `POST /api/identity/auth/logout` (Bearer) `{"refresh_token": "…"}` → 204, idempotent.
**Me** — `GET /api/identity/me` (Bearer) → `{"id", "full_name", "role", "kyc_status", "address": null}`.
**JWKS** — `GET /api/identity/.well-known/jwks.json` → `{"keys": [{"kty":"RSA","n","e","kid","alg":"RS256","use":"sig"}]}`.
**Access-token claims:** `sub` (user UUID), `role` (CITIZEN|DISPATCHER|WORKER|MANAGER), `kyc_status` (UNVERIFIED|PENDING|VERIFIED|REJECTED), `phone` (E.164), `iss=citypulse-identity`, `aud=citypulse`, `iat`, `exp`, `jti`; header `kid`.

**Auth error codes (problem+json, D-M3-18):** 401 `AUTH_REQUIRED` (+ `WWW-Authenticate: Bearer`), 401 `TOKEN_INVALID`, 401 `TOKEN_EXPIRED`, 401 `TOKEN_REVOKED`, 403 `AUTH_ROLE_FORBIDDEN`, 403 `KYC_REQUIRED`, 503 `SERVICE_UNAVAILABLE` (retryable; no JWKS keys loaded yet at startup).

**Using the guard in civic / emergency (Phase 2+):**
```python
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends
from citypulse_common.auth import Principal, current_principal, require_roles, require_kyc_verified

router = APIRouter(tags=["Workflow"])

@router.post("/tickets/{ticket_id}/assignments", summary="Assign a crew")
async def assign(ticket_id: UUID, who: Annotated[Principal, Depends(require_roles("MANAGER"))]) -> ...:
    ...  # who.sub, who.role, who.kyc_status (who.phone exists but never log it)

@router.post("/tickets", summary="Report a defect")
async def report(who: Annotated[Principal, Depends(require_kyc_verified)]) -> ...: ...
```
- Keys come from `jwks_lifespan()` already wired in `main.py`; tests inject keys with `set_key_source(app, StaticKeySource([public_key]))` (see `civic/tests/test_auth_guard.py`).
- WebSockets (P4-02): call `await verify_access_token(token, get_key_source(app))` on the first `auth` frame; catch `AuthError` and close with its code.
- Seed accounts (password `CityPulse-dev-2026` locally): manager `+201000000001`, dispatchers `…0002`/`…0003`, workers `…0004`–`…0008`, citizens `…0009`/`…0010` — see `infra/seed/seed_manifest.json`.
- The gateway's static console image only picks up web changes on `docker compose up -d --build`.
