# P0-01 — Completion Report

| Field | Value |
|---|---|
| Task | P0-01 — Compose stack, infra init, gateway skeleton, secrets and Makefile |
| Member | Moaz Wael |
| Agent / model | Claude Code — Claude Opus 5.5 (`claude-opus-5-5`) |
| Branch | `feat/P0-01-compose-infra` @ `cc26d71` (code) + this report commit |
| PR | not opened yet (the member opens it) |
| Rebased on `origin/dev` at | `9a1aef0` (P0-02 merged) |
| Overall status | ⚠️ Complete with open issues: worker blocked on P0-03; two files need a manual step (§7) |

## 1. Summary
- `compose.yaml` runs the full stack: gateway, identity, civic, emergency, worker, postgres, redis, minio, the one-shot `minio-init`, and the `migrate-*` / `seed` placeholders (profile `migrations`). It has the `edge` + `backend` networks, health checks, health-based start order and `restart: unless-stopped`. Each Docker secret is mounted only into the containers CLAUDE.md §6 lists.
- PostgreSQL init creates `identity_db` and `citypulse_db`, the four least-privilege logins (`emergency_svc` is SELECT-only, including future tables), the `civic` and `emergency` schemas owned by the admin, and the extensions. Redis runs AOF `everysec` and `noeviction`; its password comes from the secret file and is never in git, in `docker inspect` or in process arguments. MinIO gets two private buckets and server-wide CORS.
- The Nginx 1.30 gateway uses Docker DNS with variable `proxy_pass`, so it starts and answers even when services are down. It covers path routing, WebSocket upgrade, `X-Request-ID` / `X-Forwarded-*`, the SAD Table 4.2 limits (no per-IP limit on `/api/emergency/sos`), and RFC 9457 problem+json for every error Nginx generates itself. Service problem+json passes through unchanged.
- `gen-keys.sh` and `gen-keys.ps1` generate every R8 secret. They are idempotent, and the FCM file is never overwritten. The Makefile wraps `infra/scripts/*.sh`, which covers smoke, db-dump/restore, demo, tunnel and android-ports.
- Verified on fresh volumes: the infra subset, then the **full stack except the worker** (gateway + identity + civic + emergency, all healthy, smoke 200 ×3). Each service's P0-02 settings authenticate to PostgreSQL with its own login and to Redis using the secret files.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `compose.yaml` | created | Full stack, R1–R9 + architect env-var contract |
| `compose.override.yaml` | created | Dev: 127.0.0.1 ports (postgres/redis configurable via `POSTGRES_HOST_PORT`/`REDIS_HOST_PORT`; services 8001–8003), bind-mounted `src` + `uvicorn --reload` (polling) |
| `compose.demo.yaml` | created | Demo: live providers, `APP_ENV=demo`, SMS gateway env for the worker only, `tunnel` service (`profiles: [tunnel]`) |
| `Makefile` | created | R10 targets → `infra/scripts/*.sh`; `seed` / `openapi` placeholders; `help` |
| `infra/postgres/init/00-dbs-roles.sh` | created | DBs, logins, schemas, grants, default privileges, per-DB `search_path` |
| `infra/postgres/init/01-extensions.sql` | created | `postgis` + `pgcrypto` (citypulse_db), `pgcrypto` (identity_db) |
| `infra/redis/redis.conf` | created | AOF everysec, noeviction, no password |
| `infra/minio/init.sh` | created | Buckets `kyc-private`, `media`; anonymous access `none`; idempotent |
| `infra/nginx/nginx.conf` | created | Log format without query strings, WS map, rate-limit zones |
| `infra/nginx/conf.d/citypulse.conf` | created | Routes, limits, `/healthz`, problem+json location, static console |
| `infra/nginx/snippets/{proxy-headers,problem-errors,problem-errors-upstream}.conf` | created | Shared proxy headers; error_page maps (upstream: 502 → 503) |
| `infra/nginx/errors/{400,401,403,404,405,413,429,500,502,503,504}.json` | created | RFC 9457 bodies (405 added per architect note) |
| `infra/nginx/html/index.html` | created | Placeholder console page |
| `infra/scripts/gen-keys.sh`, `gen-keys.ps1` | created | Secrets generator (R8) |
| `infra/scripts/{db-dump,db-restore,android-ports,smoke,tunnel}.sh` | created | As named |
| `infra/scripts/{up,down,ps,logs,reset,demo,sync-agent-docs}.sh` | created | Thin wrappers implied by R10 ("each wraps a script") |
| `infra/secrets/.gitkeep`, `infra/backups/.gitkeep` | created | Keep folders |
| `.gitignore` | edited | Added `infra/backups/*`, `!infra/backups/.gitkeep`, `*.dump` |
| `docs/m3/reports/P0-01_REPORT.md` | created | This report |

**Not created by the agent (manual step, §7):** `.env.example` and `infra/secrets/README.md`. The project's `.claude/settings.json` denies the agent access to `./.env.*` and `./infra/secrets/**`, and that rule also blocks writing these two non-secret files. The agent did not work around the rule. Their full content is in **Appendix A and B** of this report and needs to be copied in (§7).

### Out-of-scope edits
| Path | Why it was necessary |
|---|---|
| none | The 7 wrapper scripts are implied by R10. No `backend/**`, `frontend/**` or `.github/workflows/*` file was touched |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 compose config ×4 | ✅ | `CONFIG_OK`. Also checked separately: base only, base + override, base + demo, base + demo `--profile tunnel` all exit 0 **without a `.env`** |
| AC2 keys | ✅ | Run 1: `12 created, 1 kept` (the existing FCM file was kept). Run 2: `0 created, 13 kept`. `stat` mtimes were identical before and after the second run (`MTIMES_UNCHANGED`); the FCM mtime and size were unchanged. `.ps1` (pwsh 7) tested in an isolated scratch copy: `13 created` then `0 created, 13 kept`; the PEM pair matches; LF endings; `aes_key` decodes to 32 bytes. `make` itself isn't installed on this Windows machine, so the identical `bash infra/scripts/gen-keys.sh` was run |
| AC3 infra subset up | ✅ | postgres/redis/minio/gateway `healthy`; `minio-init Exited (0)` |
| AC4 postgres | ✅ | Both DBs exist; `\dn` lists `civic` and `emergency` (owner `postgres`); `POSTGIS="3.6.4"`. `emergency_svc`: `ERROR: permission denied for schema emergency` (CREATE) and `permission denied for table` (INSERT). `emergency_archive`: `INSERT 0 1` + `SELECT` on an admin-created table (default privileges work). See note ¹ |
| AC5 redis | ✅ | `NOAUTH Authentication required.` → with password `PONG`; `appendfsync everysec`, `appendonly yes`, `maxmemory-policy noeviction`. The server runs as uid 999 (redis); the password never appears in logs (`grep -c requirepass` = 0) |
| AC6 minio | ✅ | `mc ls`: `kyc-private/`, `media/`; `mc anonymous get` → `private` for both; anonymous `curl /media/x` → `403` |
| AC7 gateway | ✅ | `/healthz` → 200 `{"status":"ok"}`; `/api/civic/anything` (service down) → 503 `application/problem+json` `SERVICE_UNAVAILABLE`, retryable; `/nope/x` → 404 problem+json; 2 MB POST → 413 problem+json `PAYLOAD_TOO_LARGE`. Extras: `POST /` → 405, `/api/foo` → 404, `/ws/emergency/console` (down) → 503, OTP burst → 429 `RATE_LIMITED`, 8× `/api/emergency/sos` → no 429 |
| AC8 ports | ✅ | `compose.yaml` alone: gateway `0.0.0.0:8080`, minio `0.0.0.0:9000` + `127.0.0.1:9001`; nothing for postgres or redis. With the override, all extra ports bind to `127.0.0.1` |
| AC9 git hygiene | ✅ | `git status --untracked-files=all infra/secrets infra/backups` → only the two `.gitkeep`. `check-ignore -v`: `.gitignore:11:*.pem infra/secrets/jwt_private.pem`, `.gitignore:56:*.dump infra/backups/x.dump` |
| AC10 LF + shellcheck | ✅ | `SH_SYNTAX_OK`; `koalaman/shellcheck:v0.11.0` reports no findings on all `.sh` files; `file` reports no CRLF; `.gitattributes` already has `*.sh eol=lf` |
| AC11 | ⚠️ | All Verification Commands pass (§4). Report written. Open items: §6 |

¹ AC4 reads "emergency_svc cannot CREATE TABLE/INSERT, emergency_archive can". `emergency_archive` **can** INSERT/UPDATE/DELETE/SELECT but **cannot** CREATE TABLE. That follows R3 itself ("`emergency_archive` (DML on schema `emergency`)"), and CLAUDE.md §4.4 agrees: migrations run as the admin login and runtime logins never run DDL. If the architect wants DDL rights for `emergency_archive`, it's a one-line `GRANT CREATE ON SCHEMA emergency`.

## 4. Verification commands — real results
Run on Windows 11 / Docker Desktop (Compose v5.8.1), Git Bash. Differences from the literal commands:
- `make` isn't installed here, so `make keys` / `make smoke` ran as `bash infra/scripts/gen-keys.sh` / `bash infra/scripts/smoke.sh`, which are the scripts the Makefile calls.
- `shellcheck` ran through `koalaman/shellcheck:v0.11.0`.
- The harness blocks `sleep 20`, so a health-wait loop replaced it.
- A native PostgreSQL on this laptop holds port 5432, so `POSTGRES_HOST_PORT=55432` was exported (dev override only).

```text
$ docker compose config -q && docker compose -f compose.yaml -f compose.demo.yaml --profile tunnel config -q && echo CONFIG_OK
CONFIG_OK
$ bash -n infra/scripts/*.sh infra/postgres/init/00-dbs-roles.sh infra/minio/init.sh && echo SH_SYNTAX_OK
SH_SYNTAX_OK
$ shellcheck infra/scripts/*.sh infra/postgres/init/*.sh infra/minio/init.sh     (docker koalaman/shellcheck:v0.11.0)
(no findings)   [one SC2164 in smoke.sh was found earlier and fixed]
$ make keys && make keys      (bash infra/scripts/gen-keys.sh x2; first-ever run: "12 created, 1 kept")
done: 0 created, 13 kept
done: 0 created, 13 kept
$ ls infra/secrets
aes_key civic_svc_password emergency_archive_password emergency_svc_password fcm-service-account.json hmac_key
identity_svc_password jwt_private.pem jwt_public.pem minio_root_password minio_root_user postgres_admin_password redis_password
$ git status --short infra/
?? infra/backups/  ?? infra/minio/  ?? infra/nginx/  ?? infra/postgres/  ?? infra/redis/  ?? infra/scripts/<new>.sh  ?? infra/secrets/
   (with --untracked-files=all: only infra/backups/.gitkeep and infra/secrets/.gitkeep, no secret files)
$ docker compose down -v
$ docker compose up -d postgres redis minio minio-init gateway  (+ wait for health) && docker compose ps -a
gateway      running   Up 7 seconds (healthy)
minio        running   Up 7 seconds (healthy)
minio-init   exited    Exited (0)
postgres     running   Up 6 seconds (healthy)
redis        running   Up 7 seconds (healthy)
$ docker compose exec postgres psql -U postgres -d citypulse_db -c "\dn" -c "select postgis_full_version();"
 civic     | postgres
 emergency | postgres
 public    | pg_database_owner
 POSTGIS="3.6.4 94d984b" [EXTENSION] PGSQL="180" GEOS="3.14.1-CAPI-1.20.5" PROJ="9.8.1 ..."
$ ... emergency_svc ... "create table emergency.t(x int);"        # must FAIL
ERROR:  permission denied for schema emergency      (exit=1)
$ docker compose exec redis redis-cli ping                          # must be NOAUTH
NOAUTH Authentication required.
$ docker compose exec redis sh -c 'redis-cli -a ... config get appendfsync'
appendfsync
everysec
$ curl -s -o /dev/null -w "%{http_code}\n" http://localhost:9000/media/x
403
$ curl -i http://localhost:8080/healthz
HTTP/1.1 200 OK / Content-Type: application/json / {"status":"ok"}
$ curl -i http://localhost:8080/api/civic/anything
HTTP/1.1 503 / Content-Type: application/problem+json / X-Request-ID: 77b0af48...
{"type":"https://citypulse.local/problems/service-unavailable","title":"Service unavailable","status":503,"detail":"The service is not available right now. Try again in a few seconds.","code":"SERVICE_UNAVAILABLE","retryable":true}
$ curl -i http://localhost:8080/nope/x
HTTP/1.1 404 / Content-Type: application/problem+json
{"type":"https://citypulse.local/problems/not-found","title":"Not found","status":404,"detail":"There is nothing at this address.","code":"NOT_FOUND","retryable":false}
$ head -c 2000000 /dev/zero | curl -i -X POST --data-binary @- http://localhost:8080/api/civic/x
HTTP/1.1 413 / Content-Type: application/problem+json
{"type":"https://citypulse.local/problems/payload-too-large","title":"Request too large","status":413,...,"code":"PAYLOAD_TOO_LARGE","retryable":false}
$ make smoke   (infra only)
GET /healthz -> 200
GET /api/identity/openapi.json -> 503 application/problem+json   (x3: civic, emergency the same)

# Full stack (architect note: run all containers after P0-02 merge) — worker excluded, blocked on P0-03
$ docker compose up -d --build gateway identity civic emergency && SMOKE_STRICT=1 make smoke
SERVICE      STATE     HEALTH     STATUS
civic        running   healthy    Up (healthy)
emergency    running   healthy    Up (healthy)
gateway      running   healthy    Up (healthy)
identity     running   healthy    Up (healthy)
minio        running   healthy    Up (healthy)
minio-init   exited    -          Exited (0)
postgres     running   healthy    Up (healthy)
redis        running   healthy    Up (healthy)
GET /healthz -> 200
GET /api/identity/openapi.json -> 200 application/json
GET /api/civic/openapi.json -> 200 application/json
GET /api/emergency/openapi.json -> 200 application/json
exit=0
$ curl -i http://localhost:8080/api/civic/anything     (civic up: the service's own problem+json passes through)
HTTP/1.1 404 / content-type: application/problem+json / x-trace-id: 3f70a578...
{"type":".../not-found","title":"Not Found","status":404,"instance":"/api/civic/anything","code":"NOT_FOUND","trace_id":"3f70a578...","retryable":false}

# Extra checks
settings -> DB/Redis from inside each container (P0-02 config + this task's secrets/logins):
  identity pg=identity_svc@identity_db redis=True
  civic    pg=civic_svc@citypulse_db   redis=True
  emergency pg=emergency_svc@citypulse_db redis=True
dev override: civic imports /app/src/civic/__init__.py (bind mount active)
restart policy: `kill 1` inside civic -> restarts=1, healthy again
MinIO CORS preflight: Origin http://localhost:5173 -> Access-Control-Allow-Origin echoed; Origin http://evil.example -> none
db-dump -> db-restore round trip: object created after the dump is gone; postgis present; emergency_svc CREATE=false;
  civic_svc CONNECT=true; identity_svc CONNECT on citypulse_db=false; per-DB search_path settings restored; apps restarted
sync-agent-docs: AGENTS.md unchanged (already identical)
$ docker compose build worker
failed to solve: failed to read dockerfile: open Dockerfile: no such file or directory     (expected: P0-03)
```
Not run: `make android-ports` (no device attached), and `make tunnel` / the `tunnel` container. Starting the tunnel would publish the laptop's gateway on a public URL, so only its compose config was validated (AC1). The member should try it once by hand before the demo.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `minio/minio` and `minio/mc` can't be pulled; `quay.io/minio/*` returns 401 | Upstream stopped publishing community images | Architect chose option A: the `pgsty` fork. Pinned `pgsty/minio:RELEASE.2026-08-04T00-00-00Z` (digest `sha256:b6bfe7239bfc83fb90d31612d9704d86039dd714f7904b3f1ad68f211e602372`) and `pgsty/mc:RELEASE.2026-11-12T00-00-00Z` (digest `sha256:b532278b7a3747dbab6fe45eebb40a653efa704e6758e24e9d9ec54fc96c1800`). The newest RELEASE tags on Docker Hub on 2026-12-02. The server image has `sh`, `mc` and `curl`, so the healthcheck is `mc ready local`. The mc image has `sh` and `mc`. Logged as **D-M3-13** |
| 2 | `mc cors set` → "functionality that is not implemented" | MinIO has no per-bucket CORS (PutBucketCors); CORS is server-wide | `MINIO_API_CORS_ALLOW_ORIGIN` on the `minio` service (localhost, 127.0.0.1, 10.\*, 172.\*, 192.168.\*, `https://*.trycloudflare.com`). Preflight verified. `init.sh` keeps buckets and policy |
| 3 | `127.0.0.1:5432` bind failed | A native PostgreSQL on the laptop already listens on 5432 | Override ports are now `${POSTGRES_HOST_PORT:-5432}` / `${REDIS_HOST_PORT:-6379}` (defaults unchanged) |
| 4 | Demo config failed without a `.env` (`NOMINATIM_CONTACT_EMAIL` was `:?` required) | The task's literal AC1 command has no `.env` | Now optional in compose; `demo.sh` warns when `NOMINATIM_CONTACT_EMAIL` / `SMS_GATEWAY_URL` are empty |
| 5 | Nginx returns 502 (not 503) for a stopped service | Docker DNS can't resolve a stopped container | `error_page 502 =503` only in proxied locations (`problem-errors-upstream.conf`) |
| 6 | `db-restore --clean` failed when objects were created after the dump, and left the apps stopped | `--clean` drops only what is in the dump; no cleanup on error | Dumps use `--create`; restore drops and re-creates the DB (`--clean --create --exit-on-error`), which also restores DB grants and role settings. A `trap` always restarts the apps that were running |
| 7 | Postgres 18 data path | `postgis/postgis:18-3.6` uses `PGDATA=/var/lib/postgresql/18/docker` and declares the volume at `/var/lib/postgresql` | Volume mounted at `/var/lib/postgresql` |
| 8 | `00-dbs-roles.sh` was first committed as mode `100644` | Git for Windows records new files without the exec bit. The postgres entrypoint *sources* a non-executable `*.sh` init file instead of running it, so a Linux/macOS clone would take an untested path. Docker Desktop on NTFS hid this | `git update-index --chmod=+x` on the init script and every `infra/scripts/*.sh` / `infra/minio/init.sh`; all now `100755` (commit `cc26d71`) |
| 9 | The 429 body said `retryable: true` | Differed from the shared rule (only 502–504 are retryable; P0-02 `_RETRYABLE_STATUSES`) | `errors/429.json` → `false`. Re-checked with an OTP burst: `404 404 404 429`, body `"retryable":false` |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Worker blocked on P0-03:** `backend/packages/worker/Dockerfile` doesn't exist, so a plain `docker compose up` fails to build `worker` | The one-command start is blocked until P0-03 merges | P0-03 adds the Dockerfile per the build contract (§10). Then re-run `docker compose up -d --build && SMOKE_STRICT=1 make smoke` (G1) |
| 2 | `.env.example` and `infra/secrets/README.md` not written by the agent | Required files are missing from the PR | Manual copy (§7) |
| 3 | `kyc-private` has no server-side encryption (SAD Table 3.19) | KYC images at rest are only as private as the bucket | Needs MinIO KMS (`MINIO_KMS_SECRET_KEY`): a later task / architect decision |
| 4 | Secret files are created `0644` | Readable by other local users on Linux/macOS | Needed because containers read them as non-root (postgres uid 999, app uid 10001). Documented in the secrets README |
| 5 | Gateway `X-Forwarded-Proto` trusts the incoming header (needed behind the Quick Tunnel) | A client could claim `https` | Low impact (no TLS decisions rely on it). Revisit in P1-04 |
| 6 | `/` serves only the placeholder (`try_files … =404`), with no SPA fallback yet | Fine until the console is bundled | P1-04 / P7 add the build and the SPA fallback (keep `/api/*`, `/ws/*` → 404 problem+json) |
| 7 | Services receive the MinIO **root** credentials (flagged by the automated security review) | A compromised service could read or delete any bucket, including `kyc-private` | Required as written by R8 / CLAUDE.md §6 ("Storage creds → identity, civic, emergency, worker"), so not changed here. Proposal in §9: per-service MinIO users with bucket/prefix-scoped policies created by `minio-init`; root stays in `minio` + `minio-init` only |
| 8 | `/api/*` body limit is 64 KB (SAD Table 4.2), `/sos` 16 KB, OTP/login 4 KB; `client_max_body_size 1m` is only the server default | As specified; final tuning is P1-04 | — |

## 7. Manual human steps needed
- [ ] **Create `.env.example`** (repo root) from **Appendix A**. It holds non-secret defaults only. Commit it on this branch as `chore(infra): add .env.example [P0-01]`.
- [ ] **Create `infra/secrets/README.md`** from **Appendix B** (`.gitignore` already allows this file). Alternatively, allow the agent a one-time write to exactly these two paths.
- [ ] Decide on `infra/secrets/.gitkeep`: the task requires it, but the member's rule says never commit anything under `infra/secrets/`. It is an empty file; the agent can drop it on request.
- [ ] On this laptop, add `POSTGRES_HOST_PORT=55432` to your local `.env`, because the native PostgreSQL uses 5432.
- [ ] Before the demo: put the real Firebase key over `infra/secrets/fcm-service-account.json` (already present here), and set `NOMINATIM_CONTACT_EMAIL` and `SMS_GATEWAY_*` in `.env`.
- [ ] Try `make tunnel` once by hand (it creates a public URL).
- [ ] Windows without `make`: use `bash infra/scripts/<name>.sh`, or `pwsh -File infra/scripts/gen-keys.ps1`.

## 8. Contract & architecture checks
- [x] Paths match CLAUDE.md §5 / SAD Table 4.2 (`/api/identity|civic|emergency/*`, `/ws/emergency/*`, no version segment). The Twilio call-status route was not added (removed by ADR-011). Gateway codes follow the architect note: `NOT_FOUND`, `METHOD_NOT_ALLOWED`, `PAYLOAD_TOO_LARGE`, `RATE_LIMITED`, `INTERNAL_ERROR`, `SERVICE_UNAVAILABLE` (502/503/504), `HTTP_ERROR` (400/401/403). `retryable: true` only for 502/503/504, matching P0-02's `_RETRYABLE_STATUSES`. `type` = `https://citypulse.local/problems/<kebab-code>`.
- [x] Env vars follow the architect note / P0-02 contract (`SERVICE_NAME`, `APP_ENV`, `LOG_LEVEL`, `SECRETS_DIR`, `DB_*`, `REDIS_*` + §9 providers). There is no `DATABASE_URL`/`REDIS_URL`, and no password inline.
- [x] No secrets or PII in code, logs or commits. Secret values were never read or printed by the agent. Redis and MinIO credentials are passed through files/env, never argv. The Nginx access log uses `$uri` (no query strings).
- [x] No new architectural elements. The MinIO image source change is D-M3-13 (same software, no ADR).
- [ ] lint-imports / OpenAPI / Design System: not applicable (infra only).

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record D-M3-13: MinIO image = `pgsty/minio` + `pgsty/mc` (pinned RELEASE tags + digests above) | `minio/minio` is no longer pullable | CLAUDE.md §2 (`minio/minio` row), Kickoff Plan §1.3 table, architecture.md §2.1 |
| Note that MinIO CORS is server-wide (`MINIO_API_CORS_ALLOW_ORIGIN`), not per bucket | The Kickoff Plan §1.1 says "CORS for PUT" in `init.sh` | Kickoff Plan §1.1 |
| `/ws` `proxy_read_timeout 3600s`; the 60 s idle rule becomes an app-level ping (P4-02) | Architect ruling 2 | SAD Table 4.2 note in the M3 report |
| `tunnel.sh` exists again (starts the Quick Tunnel profile, unlike the old VM script) | Architect ruling 1 | ADR-013 Decision item 5 wording |
| Per-service MinIO users with scoped policies (identity → `kyc-private/*`; civic → `media/civic-media/*`; emergency → `media/emergency-media/*`; worker → what its consumers need), created by `minio-init`; root credentials only in `minio` + `minio-init` | Least privilege; automated security review finding on `compose.yaml` | CLAUDE.md §6 ("Storage creds" row), task R8, `infra/secrets/README.md` |
| `POSTGRES_HOST_PORT` / `REDIS_HOST_PORT` dev variables | Laptops with a native PostgreSQL/Redis | CLAUDE.md §9 table (optional) |

## 10. Notes for the next task / reviewer

### How P0-02 / P0-03 images plug in (build contract R2, unchanged) — for the G1 full-stack check
- `identity`, `civic`, `emergency`, `worker`: `build: { context: ./backend, dockerfile: packages/<name>/Dockerfile }`. Containers listen on **8000**. Healthcheck `curl -fsS http://localhost:8000/healthz` for the three services. The worker's is `python -m worker.healthcheck` (exit 0).
- **Env per service** (from `x-service-env` + per-service lines): `SERVICE_NAME`, `APP_ENV`, `LOG_LEVEL`, `SECRETS_DIR=/run/secrets`, `DB_HOST=postgres`, `DB_PORT=5432`, `DB_NAME`, `DB_USER`, `DB_PASSWORD_SECRET`, `REDIS_HOST=redis`, `REDIS_PORT=6379`, `REDIS_DB=0`, `REDIS_PASSWORD_SECRET=redis_password`, `STORAGE_PUBLIC_ENDPOINT`, `SMS_PROVIDER`, `VOICE_PROVIDER`, `PUSH_PROVIDER`, `GEOCODER_PROVIDER`, `MAP_STYLE_URL`, `PUBLIC_BASE_URL`, `WEBRTC_ICE_SERVERS`. Identity also gets `NOMINATIM_CONTACT_EMAIL`; the worker gets `SMS_GATEWAY_URL` (+ `SMS_GATEWAY_USERNAME`/`PASSWORD` in demo).
  - identity: `identity_db` / `identity_svc` / `identity_svc_password`
  - civic: `citypulse_db` / `civic_svc` / `civic_svc_password`
  - emergency: `citypulse_db` / `emergency_svc` / `emergency_svc_password`
  - worker: no `DB_NAME`/`DB_USER` (one pool per module in P1). Secret files `identity_svc_password`, `civic_svc_password`, `emergency_archive_password` are mounted, so P1 builds each URL from `DB_HOST`/`DB_PORT` + the fixed login/DB names.
- **Secrets at `/run/secrets/<name>`:** `jwt_private` (identity), `jwt_public` (identity, civic, emergency), `aes_key`, `hmac_key`, `fcm_service_account` (worker), the DB passwords per login as above, `redis_password` (all four), `minio_root_user` + `minio_root_password` (all four), `postgres_admin_password` (postgres, migrate-*, seed). Secret names have no extension (`jwt_private`, not `jwt_private.pem`).
- **G1 check once P0-03 merges:** `make keys && docker compose up -d --build && SMOKE_STRICT=1 make smoke`, plus `docker compose ps worker` → healthy.
- Dev override: `PYTHONPATH=/app/src` shadows the installed package with the bind-mounted `src` (verified). If a service adds a new top-level package, add its mount there.
- P1-01: replace the placeholder `command` of `migrate-*` with Alembic, drop `profiles: [migrations]`, and make services `depends_on: migrate-*: service_completed_successfully`. They already run as the admin login with `postgres_admin_password`. Default privileges are granted **for the admin role**, so tables created by migrations get the right grants automatically.
- P1-02: `seed` placeholder likewise (it currently builds from the civic Dockerfile; choose the right image).
- P1-04: final rate-limit tuning, SPA fallback, web build volume in `gateway`.

## Appendix A — `.env.example` (repo root; copy verbatim)

```dotenv
# CityPulse - non-secret settings. Copy to `.env` (gitignored) only if you need to change a
# default. Secrets (passwords, keys) are NOT here: they are files in infra/secrets/ (make keys).
# Every value below is the default compose already uses when .env is absent.

# --- runtime
APP_ENV=local
LOG_LEVEL=INFO

# --- provider switches (CLAUDE.md §9). compose.demo.yaml forces the live values:
#     android_gateway / webrtc / fcm / nominatim
SMS_PROVIDER=console
VOICE_PROVIDER=fake
PUSH_PROVIDER=log
GEOCODER_PROVIDER=fake

# --- Nominatim reverse geocoding (ADR-012). Required for the demo; locally set it and
#     GEOCODER_PROVIDER=nominatim to use the live service. Team contact address, not personal data.
NOMINATIM_CONTACT_EMAIL=

# --- SMS Gateway for Android (ADR-012) - demo only, read by the worker only.
#     Real values live in your local .env (never committed) / the team secrets file.
SMS_GATEWAY_URL=
SMS_GATEWAY_USERNAME=
SMS_GATEWAY_PASSWORD=

# --- object storage: what the phone/browser can reach (presigned URLs are signed for this host)
#     emulator/USB phone: http://localhost:9000 + `make android-ports`
#     phone on the same Wi-Fi: http://<laptop-LAN-IP>:9000
STORAGE_PUBLIC_ENDPOINT=http://localhost:9000

# --- public URL when the `tunnel` profile is used (https://<random>.trycloudflare.com)
PUBLIC_BASE_URL=

# --- maps (OpenFreeMap, no token)
MAP_STYLE_URL=https://tiles.openfreemap.org/styles/liberty
VITE_MAP_STYLE_URL=https://tiles.openfreemap.org/styles/liberty

# --- WebRTC ICE servers for the FR-13 call (ADR-011); JSON list. Same-network devices need no TURN.
WEBRTC_ICE_SERVERS=[{"urls":"stun:stun.l.google.com:19302"}]

# --- dev override: host ports for direct DB/Redis access (127.0.0.1 only). Change if taken,
#     e.g. by a PostgreSQL installed on the laptop.
POSTGRES_HOST_PORT=5432
REDIS_HOST_PORT=6379
```

## Appendix B — `infra/secrets/README.md` (copy verbatim)

````markdown
# infra/secrets/ — Docker secret files (never committed)

Everything in this folder except this README and `.gitkeep` is gitignored. The repo is public:
never commit, paste, log or screenshot these files.

## Generate

```bash
make keys                              # or: bash infra/scripts/gen-keys.sh
pwsh -File infra/scripts/gen-keys.ps1  # Windows without bash (PowerShell 7+, or 5.1 with openssl)
```

Both scripts write identical files. They are idempotent: existing files are kept. To regenerate
everything use `make keys FORCE=1` / `gen-keys.sh --force` / `gen-keys.ps1 -Force`, then
`make reset`. PostgreSQL logins are created only on the first start of an empty `pgdata`
volume, so new DB passwords need a fresh volume.

`fcm-service-account.json` is **never** overwritten, not even with `--force`. If it is missing,
the scripts write the placeholder `{}` (push then stays disabled). Copy the real Firebase key
from the team secrets file over it for the demo.

## Files

Compose mounts each file at `/run/secrets/<secret name>`, and only into the containers listed
below (CLAUDE.md §6).

| File | Secret name | Content | Read by |
|---|---|---|---|
| `jwt_private.pem` | `jwt_private` | RSA 3072 private key, PKCS#8 PEM (RS256 signing) | identity |
| `jwt_public.pem` | `jwt_public` | Matching public key, SPKI PEM | identity, civic, emergency |
| `aes_key` | `aes_key` | 32 random bytes, base64 (AES-256-GCM for KYC fields) | worker |
| `hmac_key` | `hmac_key` | 32 random bytes, base64 | worker |
| `postgres_admin_password` | same | Admin login (`postgres`); migrations + init | postgres, migrate-* jobs, seed |
| `identity_svc_password` | same | Login `identity_svc` → `identity_db` | postgres (init), identity, worker |
| `civic_svc_password` | same | Login `civic_svc` → schema `civic` | postgres (init), civic, worker |
| `emergency_svc_password` | same | Login `emergency_svc` → schema `emergency`, SELECT only | postgres (init), emergency |
| `emergency_archive_password` | same | Login `emergency_archive` → schema `emergency`, read/write | postgres (init), worker |
| `redis_password` | same | Redis `requirepass` | redis, identity, civic, emergency, worker |
| `minio_root_user` | same | MinIO root user | minio, minio-init, identity, civic, emergency, worker, seed |
| `minio_root_password` | same | MinIO root password | same as above |
| `fcm-service-account.json` | `fcm_service_account` | Firebase service account (placeholder `{}` until replaced) | worker |

Passwords are 48 hex characters (192 bits) with no trailing newline. Readers strip whitespace
anyway.

## Permissions

The files are created world-readable (`0644`) because the containers read them as non-root
users (`postgres`, `app` uid 10001). Protect the folder through your user account; do not copy
it to shared drives.
````
