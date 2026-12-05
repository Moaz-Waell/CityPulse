# P1-06 — Completion Report

| Field | Value |
|---|---|
| Task | P1-06 — Phase 1 wrap-up: hardening and doc fixes from the P1-03 / P1-05 reviews |
| Member | Moaz (git identity: Moaz Wael) |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `chore/P1-06-phase1-wrapup` (R1–R7, report) · `docs/P1-06-notes` (R8, R9, task file) — split as decided by the member (protected-docs is a required check) |
| PR | not opened yet (member pushes both branches and opens the PRs) |
| Rebased on `origin/dev` at | `8c42d70` (see §4, "rebase") |
| Overall status | ⚠️ Complete with open issues: one AC6 check (redis password not in `docker inspect`/logs) has to be run by the member, see §7 |

## 1. Summary
- **R1/R2:** `.gitattributes` now forces LF for every listed text type, CRLF for `*.ps1`, `binary` for images, fonts and keystores. `git add --renormalize .` changed **no file** (the index already had 0 CRLF files), so the R1 commit contains only `.gitattributes`. `.playwright-mcp/` is gitignored.
- **R3:** the login rate limit already existed (P0-01/P1-04) and matches SAD Table 4.2. Nothing was changed, and **no refresh limit was added** (member decision Q2).
- **R4:** the CSP moved out of `security-headers.conf` into a new `csp.conf` that only `/`, `/index.html` and `/assets/` include. `/api/*`, `/ws/*` and gateway error pages keep `nosniff`, `Referrer-Policy` and `X-Frame-Options` but no longer carry the CSP. `child-src blob:` was added. There were zero CSP violations on `/login`, `/civic` (map visible), `/triage` and `/dispatcher`.
- **R5:** `gen-keys.sh` and `gen-keys.ps1` take `SECRETS_DIR`, remove empty directories that Docker created at secret paths, stop **before writing anything** if such a directory is not empty, and verify every secret is a regular non-empty file at the end. `make up` now depends on a new `make preflight`.
- **R6:** redis gets `tmpfs: [/tmp]`, so every start has a fresh `/tmp`. Two `docker compose restart redis` runs left it healthy both times.
- **R7:** `_NATIONAL` uses `[0-9]` instead of `\d`, so Arabic-Indic digits are rejected. The accepted ASCII set is unchanged, and a test proves it.

## 2. Files created / edited
Branch `chore/P1-06-phase1-wrapup`:

| Path | Action | What changed |
|---|---|---|
| `.gitattributes` | edited (the task said "create"; the file already existed) | `* text=auto eol=lf`; explicit `eol=lf` for `*.sh *.bash *.py *.ts *.tsx *.js *.json *.dart *.md *.yaml *.yml *.toml *.sql *.conf *.arb *.mmd *.puml Dockerfile Dockerfile.*`; `*.ps1 text eol=crlf`; `binary` for `*.png *.jpg *.jpeg *.webp *.ico *.pdf *.ttf *.otf *.woff *.woff2 *.jar *.keystore` |
| `.gitignore` | edited | `.playwright-mcp/` |
| `infra/nginx/snippets/security-headers.conf` | edited | Now only `nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY` (every response) |
| `infra/nginx/snippets/csp.conf` | created | Console-only CSP; every extra source is commented |
| `infra/nginx/conf.d/citypulse.conf` | edited | `location /`, `= /index.html` and `/assets/` include `security-headers.conf` + `csp.conf` |
| `infra/nginx/render-csp.mjs` | edited | Comment and usage text: it now fills `csp.conf` |
| `infra/nginx/Dockerfile` | edited | Hash placeholder is rendered into `csp.conf` instead of `security-headers.conf` |
| `infra/scripts/gen-keys.sh` | edited | `SECRETS_DIR`, `SECRETS` list, `clear_dir` (pre-scan of all names), `check` after writing |
| `infra/scripts/gen-keys.ps1` | edited | Same: `$env:SECRETS_DIR`, `Clear-SecretDirectory`, `Test-SecretFile`, final check (file stays CRLF) |
| `Makefile` | edited | New `preflight` target; `up: preflight` |
| `compose.yaml` | edited (redis service only) | `tmpfs: [/tmp]` + comment |
| `backend/packages/identity/src/identity/domain/users.py` | edited | `_NATIONAL` digit class |
| `backend/packages/identity/tests/test_passwords_phone.py` | edited | `test_non_ascii_digits_are_invalid` (4 cases), `test_ascii_forms_still_valid` (2), `test_ascii_only_change_keeps_the_accepted_prefixes` |
| `docs/m3/reports/P1-06_REPORT.md`, `docs/m3/reports/assets/P1-06_civic_map_csp.png` | created | This report + map screenshot |

Branch `docs/P1-06-notes` (one commit `c33ac45`, `docs(docs): Phase 1 notes and P1-06 task [P1-06]`):

| Path | Action | What changed |
|---|---|---|
| `CLAUDE.md` | edited | New **§11 Local setup notes** (R8) + "Last revised" entry |
| `AGENTS.md` | edited | Copied from `CLAUDE.md` by `infra/scripts/sync-agent-docs.sh` |
| `docs/project/architecture.md` | edited | New **§13 Phase 1 session and login rules** with the R9 text verbatim |
| `docs/m3/tasks/P1-06.md` | added | The task prompt (it was untracked) |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `infra/nginx/**` instead of `infra/gateway/**` | The gateway config lives in `infra/nginx/`; `infra/gateway/` does not exist (approved) |
| `infra/nginx/Dockerfile`, `infra/nginx/render-csp.mjs`, new `infra/nginx/snippets/csp.conf` | The inline-script hash is rendered at build time into the file that holds the CSP; the CSP moved, so the build step follows it (approved) |
| `infra/scripts/smoke.sh` | `make smoke` asserted the CSP on `/api/nope` and `/api/emergency/nope`. It now asserts the three common headers on every path, the CSP on `/`, the asset and `/civic`, and **no** CSP on the two `/api` paths. Without this, AC6 (`SMOKE_STRICT=1 make smoke`) would fail |

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | Renormalize commit `de3669e` changes only `.gitattributes`; `git diff de3669e~1 de3669e --ignore-cr-at-eol --stat -- . ':!.gitattributes'` is empty. After `export_openapi.py` + `npm run gen:api` on Windows, `git status --short` lists only the untracked report files (§4) |
| AC2 | ✅ | `git check-ignore -v .playwright-mcp/x` → `.gitignore:62:.playwright-mcp/	.playwright-mcp/x` |
| AC3 | ✅ | Existing lines unchanged (below). A valid login gave `200`; then 20 wrong-password logins gave `401 ×5` and `429 ×15`, with the standard `RATE_LIMITED` problem+json body. Browser logins a minute later were `200` again |
| AC4 | ✅ | `curl -sI /` shows CSP + `nosniff` + `Referrer-Policy` + `X-Frame-Options`; jwks, `/api/nope`, `/ws/nope` have 0 CSP lines and keep the other headers. Playwright on the built gateway: `/login` 0 messages, `/civic` 0 errors (3 MapLibre style warnings, not CSP), `/triage` 0 messages, `/dispatcher` 0 errors (same 3 style warnings). Map screenshot: `docs/m3/reports/assets/P1-06_civic_map_csp.png` (tiles, Arabic/Latin labels and attribution visible) |
| AC5 | ✅ | bash and pwsh: an empty planted dir is removed and a real file written; a non-empty dir exits `1` before any secret is written; no value printed. `make up` with a missing / empty / directory secret fails in `preflight` and `up.sh` does not run (GNU make in an `alpine:3.22` container; no `make` on this Windows machine) |
| AC6 | ⚠️ | Restart ×2 → `healthy` both times, 0 "Permission denied" / "cannot create" lines; `down` + `up -d --build` → every service healthy, jobs `Exited (0)`; `SMOKE_STRICT=1` smoke exit 0. Redis command line holds only `$(tr … < /run/secrets/redis_password)`. **Not run by the agent:** grep of the password value in `docker inspect` / logs. The command reads the secret file and was blocked by the agent's permission guard, so the member runs it (§7) |
| AC7 | ✅ | `uv run pytest -q packages/identity` → `118 passed`. With the old regex, `test_non_ascii_digits_are_invalid` fails on the `010…` Arabic-Indic and Persian cases (2 failed), so the test catches the bug |
| AC8 | ✅ (on `docs/P1-06-notes`) | `diff CLAUDE.md AGENTS.md` empty → `IDENTICAL`; CLAUDE.md §11 holds the R8 notes; architecture.md §13 holds R9 verbatim |
| AC9 | ⚠️ | All commands below pass except the one in AC6 that the member must run. 0 AI-attribution matches in the commit messages; author `Moaz Wael` on every commit |

**R3, existing lines (unchanged):**
```nginx
# infra/nginx/nginx.conf
limit_req_zone $binary_remote_addr zone=login_ip:10m rate=10r/m;
limit_req_status  429;
# infra/nginx/conf.d/citypulse.conf
location = /api/identity/auth/login {
    set $upstream identity:8000;
    limit_req zone=login_ip burst=5 nodelay;
    client_max_body_size 4k;
    proxy_read_timeout 10s;
```
SAD Table 4.2: `/api/identity/auth/login | 10 req/min per IP | 4 KB | 10 s`. The table has no `/auth/refresh` row, so refresh keeps the general `/api/identity/` limit (`api_ip`, 30 r/s, burst 60).

**R4, CSP served on `/` (built image):**
```text
default-src 'self'; script-src 'self' 'sha256-KdFNXLSNUq3YUasfQrLmbMDLDidl0R5Q2icW+2+paXc='; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://tiles.openfreemap.org; font-src 'self' data:; connect-src 'self' https://tiles.openfreemap.org ws://localhost:8080 wss://localhost:8080; worker-src 'self' blob:; child-src blob:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'
```
Sources beyond the P1-06 baseline, with reasons:

| Extra | Why the console needs it |
|---|---|
| `script-src 'sha256-…'` | The inline theme script in `index.html` (sets `data-theme` before first paint, no flash). The hash is computed from the built file by `render-csp.mjs`; no `'unsafe-inline'` for scripts |
| `font-src data:` | Vite inlines small `@fontsource` font files as `data:` URLs |
| `connect-src ws://$http_host wss://$http_host` | Dispatcher feed `/ws/emergency/console`. Spelled out because older engines do not match `ws:` against `'self'`; `$http_host` keeps it same-origin, also behind the tunnel |

`style-src 'unsafe-inline'` was already in the baseline (Radix dialogs inject a `<style>` for the scroll lock). Style, tiles, glyphs and sprites of the OpenFreeMap `liberty` style all come from `https://tiles.openfreemap.org`, which the baseline already allows. "`/api/*` responses are unchanged" in the task means bodies and behaviour: the only `/api/*` header change is that the CSP is gone (member decision Q3).

**R7, patterns:** old `_NATIONAL = re.compile(r"1[0125]\d{8}")` → new `_NATIONAL = re.compile(r"1[0125][0-9]{8}")`. Same prefixes and length. Only `\d` (any Unicode decimal digit) became `[0-9]`. `test_ascii_only_change_keeps_the_accepted_prefixes` compares the new pattern with `re.compile(r"1[0125]\d{8}", re.ASCII)` over every ASCII two-digit prefix.

## 4. Verification commands — real results
```text
# line endings (branch chore/P1-06-phase1-wrapup)
$ git show --stat de3669e
de3669e Moaz Wael chore(infra): enforce LF line endings via .gitattributes [P1-06]
 .gitattributes | 44 +++++++++++++++++++++++++++++++++++---------
 1 file changed, 35 insertions(+), 9 deletions(-)
$ git diff de3669e~1 de3669e --ignore-cr-at-eol --stat -- . ':!.gitattributes'
(empty)
$ git add --renormalize .   (before the commit)  ->  only .gitattributes staged
$ cd backend && uv run python scripts/export_openapi.py && cd ../frontend/web && npm run gen:api && cd ../.. && git status --short
wrote docs/api/openapi-{identity,civic,emergency}.json
gen:api: wrote src/shared/api/generated/openapi-{civic,emergency,identity}.ts
?? docs/m3/reports/assets/P1-06_civic_map_csp.png      (report asset, committed with the report)
?? docs/m3/tasks/P1-06.md                               (committed on docs/P1-06-notes instead)

# backend
$ uv run ruff check .                 All checks passed!
$ uv run ruff format --check .        124 files already formatted
$ uv run mypy packages scripts        Success: no issues found in 113 source files
$ uv run lint-imports                 Contracts: 9 kept, 0 broken.
$ uv run pytest -q packages/identity  118 passed

# secrets script (bash; SECRETS_DIR = mktemp -d)
empty dir planted at redis_password (and jwt_public.pem):
  removed empty directory jwt_public.pem (created by Docker)
  removed empty directory redis_password (created by Docker)
  created  ... (13 files)          done: 13 created, 0 kept   exit=0
  ls: every secret a regular file, sizes 2..2524 bytes; rerun -> 0 created, 13 kept
non-empty dir planted at redis_password/x:
  error: <dir>/redis_password is a directory with files in it, not a secret file.
         Move its contents away, delete it, then run 'make keys' again.
  exit=1   (no secret was written: the folder still holds only redis_password/)
# same with pwsh -File infra/scripts/gen-keys.ps1 and $env:SECRETS_DIR:
  empty dir -> "removed empty directory redis_password (created by Docker)", 13 created, exit=0
  non-empty dir -> Write-Error "...is a directory with files in it...", exit=1, nothing written
# make preflight (GNU make in alpine:3.22, repo mounted read-only)
  real tree:   preflight: all secrets present   exit=0
  broken copy: preflight: infra/secrets/aes_key is a directory (created by Docker), not a secret file
               preflight: infra/secrets/hmac_key is empty
               preflight: infra/secrets/redis_password is missing
               preflight: run 'make keys' first (it also removes empty directories Docker created)
               make: *** [Makefile:19: preflight] Error 1   (up.sh not run)

# stack
$ docker compose down && docker compose up -d --build
  all services healthy; migrate-*, minio-init, seed, seed-identity Exited (0)
$ docker compose restart redis (x2, polled health up to 30 s)
  restart 1: redis healthy
  restart 2: redis healthy
  "permission denied|cannot create" lines in redis logs: 0
$ docker inspect -f '{{json .HostConfig.Tmpfs}}' citypulse-redis-1   {"/tmp":""}
$ SMOKE_STRICT=1 bash infra/scripts/smoke.sh     (= make smoke; no make on this machine)
  GET / 200, asset 200, /civic 200 (CSP present); /api/nope 404, /api/emergency/nope 404 (no CSP)
  smoke: done   exit=0
$ docker inspect citypulse-redis-1 | grep -ci "$(cat infra/secrets/redis_password)"
  NOT RUN by the agent (blocked: reads the secret) -> member, §7

# gateway
$ curl -sI localhost:8080/ | grep -iE "content-security-policy|x-content-type-options|referrer-policy"
  X-Content-Type-Options: nosniff / Referrer-Policy: no-referrer / Content-Security-Policy: default-src 'self'; ...
$ curl -sI localhost:8080/api/identity/.well-known/jwks.json | grep -ci content-security-policy
  0     (HEAD -> 405 problem+json from the service; a GET is 200 application/json, also 0 CSP)
$ for i in $(seq 1 20); do curl ... wrong-password ...; done
  (after 1 valid login = 200)  401 401 401 401 401 429 429 429 429 429 429 429 429 429 429 429 429 429 429 429
  429 body: {"type":"https://citypulse.local/problems/rate-limited","title":"Too many requests","status":429,
             "detail":"Too many requests from this network. Wait a moment and try again.","code":"RATE_LIMITED","retryable":false}

# docs (branch docs/P1-06-notes)
$ diff CLAUDE.md AGENTS.md && echo IDENTICAL      IDENTICAL
  (CI agent-docs runs `cmp --silent CLAUDE.md AGENTS.md`: same result)
# protected-docs, simulated with the CI regex
  chore/P1-06-phase1-wrapup: no protected path changed vs origin/dev
  docs/P1-06-notes: docs/* branch -> protected docs allowed
```

**Rebase and re-verify (after all commits):**
```text
$ git fetch origin                       origin/dev = 8c42d70 (unchanged)
$ git rebase origin/dev                  Current branch chore/P1-06-phase1-wrapup is up to date.
$ git -C ../CityPulse-docs rebase origin/dev   Current branch docs/P1-06-notes is up to date.
chore branch: ruff All checks passed! · format 124 files already formatted · mypy no issues in 113 files
              · lint-imports 9 kept, 0 broken · pytest packages/identity 118 passed
              · protected paths changed vs origin/dev: 0 · AI-attribution matches: 0
docs branch:  cmp --silent CLAUDE.md AGENTS.md -> IDENTICAL · AI-attribution matches: 0 · author Moaz Wael
extra greps:  no other file (incl. .github/, tests/) expects the CSP on /api/*; no tracked *.bat / *.cmd
              (so `* text=auto eol=lf` cannot break a cmd.exe script)
```
`origin/dev` did not move, so the stack, smoke and Playwright results above (same commits) still stand.

**Redis password evidence that does not read the secret:** `docker inspect -f '{{json .Config.Env}}' citypulse-redis-1` → `["PATH=…","REDIS_VERSION=8.10.3"]` (no password variable). `{{json .State.Health.Log}}` → 5 entries, all with `"Output":""` (the healthcheck passes the password via `REDISCLI_AUTH` read inside the container and prints nothing).

**PR CI:** not run yet (no push, as instructed). The member pastes `backend · web · agent-docs · protected-docs · no-ai-attribution` here after pushing.

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | Moving the CSP off `/api/*` broke `smoke.sh` | Smoke asserted the CSP on every checked path | Smoke checks the CSP only on console paths and asserts its **absence** on `/api` paths (out-of-scope edit, §2) |
| 2 | The first `gen-keys.sh` version found a non-empty directory only halfway through, after writing other secrets | Checked per secret, just before its write | All names are scanned first, so a non-empty directory stops the script before any write |
| 3 | `ruff` RUF001 rejected Arabic-Indic literals in the tests | Ambiguous-character rule | Test strings are built with `str.maketrans` + `chr(0x0660 + i)`, so the source stays ASCII |
| 4 | `npm run gen:api` failed: `Cannot find package 'openapi-typescript'` | Stale local `node_modules` | `npm ci` (lockfile unchanged), then the command passed |
| 5 | `uv run pytest` failed: `No module named 'argon2'` | Local venv not synced after P1-03 | `uv sync --all-packages --frozen` (lockfile unchanged) |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | The R8 text named only SAD Table 4.6 for WebSocket frames | 4.6 is the tracking channel (with the close codes); the console feed is Table **4.7** | The CLAUDE.md note names both 4.6 and 4.7. Architect to confirm the wording |
| 2 | `make preflight` runs only for `make up`; a direct `docker compose up` skips it | Docker can still create directories if someone skips `make keys` | Re-run `make keys` (CLAUDE.md §11 says so). A compose-level check would need a new container or script, out of scope |
| 3 | OpenFreeMap `liberty` logs 3 MapLibre filter warnings (`highway-shield…`, `road_shield_us`) | Console noise only; no CSP or render problem | None (third-party style) |
| 4 | `make` is not installed on this Windows machine | `make` targets were run as their scripts, or with GNU make in a container | None |

## 7. Manual human steps needed
- [ ] Run the redis password check from AC6 yourself (the agent was not allowed to read the secret). Each must print `0`:
  `docker inspect citypulse-redis-1 | grep -ci "$(cat infra/secrets/redis_password)"` and
  `docker compose logs redis | grep -ci "$(cat infra/secrets/redis_password)"`. Paste the two numbers into AC6 and §4.
- [ ] Push both branches and open two PRs into `dev`: `chore/P1-06-phase1-wrapup` (code + report) and `docs/P1-06-notes` (CLAUDE.md, AGENTS.md, architecture.md, task file). Paste the CI checks into §4.
- [ ] `docs/P1-06-notes` is checked out in a second worktree at `C:\Users\moazw\CityPulse-docs`. `git push origin docs/P1-06-notes` works from either folder. To switch to that branch in the main folder, first run `git worktree remove ../CityPulse-docs`.
- [ ] The untracked `docs/m3/tasks/P1-06.md` in the main folder was removed after checking that it is byte-identical to the copy committed on `docs/P1-06-notes`, so pulling `dev` after that merge will not complain.
- [ ] Teammates with an old checkout: after pulling, run `make keys` once (cleans Docker-made directories) and `docker compose up -d --build` (gateway image and redis `tmpfs`).

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes match SAD Section 4: no route changes; 429 reuses `RATE_LIMITED`
- [x] `uv run lint-imports` passes (9 kept)
- [x] No secrets or PII in code, logs, fixtures, or commits (scripts never print values; the dev seed password is the public default from `compose.yaml`)
- [x] OpenAPI export unchanged (re-export produced no diff)
- [x] Design System: no UI work
- [x] No AI attribution in any commit (0 matches)
- [x] Commits authored by `Moaz Wael`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Decide whether `/auth/refresh` gets its own per-IP limit | Not in SAD Table 4.2; P1-06 deliberately left it on the general `api_ip` limit (member decision). A per-IP refresh limit would hit phones behind carrier-grade NAT | SAD Table 4.2 |

## 10. Notes for the next task / reviewer
- Any new console location in `citypulse.conf` that sets its own `add_header` must include **both** `security-headers.conf` and `csp.conf`. API/WS locations include only `security-headers.conf` (via `proxy-headers.conf`).
- `gen-keys.*` keep a `SECRETS` list. Add new compose secrets there as well as in `compose.yaml`; `make preflight` reads `compose.yaml` directly.

### Commits
`chore/P1-06-phase1-wrapup`:
```text
de3669e chore(infra): enforce LF line endings via .gitattributes [P1-06]
6391b94 chore(infra): ignore .playwright-mcp tool output [P1-06]
a725445 fix(identity): accept only ASCII digits in phone numbers [P1-06]
8001e72 chore(gateway): send the CSP only with console files [P1-06]
a878f82 fix(infra): gen-keys clears Docker-made directories, make up checks secrets [P1-06]
ba3d5d9 fix(infra): restart-safe redis with a tmpfs /tmp [P1-06]
+ docs(infra): add P1-06 report [P1-06]
```
`docs/P1-06-notes`:
```text
c33ac45 docs(docs): Phase 1 notes and P1-06 task [P1-06]
```
