# Gate G2: Phase 1 clean-clone check (2 laptops)

> **Who:** Moaz (laptop A) and Shahd (laptop B). David's 8 GB laptop is not used for the gate. Both run every step and send the outputs marked 📤 to the architect.
> **Shell:** Git Bash on Windows unless a step says otherwise. No `make`? Run what it wraps: `make keys` = `bash infra/scripts/gen-keys.sh`, `make smoke` = `bash infra/scripts/smoke.sh`.
> **Pass condition (tracker G2):** Phase 1 (P1-01..P1-06, PRs #15 to #23) is on `dev`. On a clean clone: migrate and seed jobs exit 0, every service is healthy, strict smoke is green, the worker consumes a test stream (integration suite green), login works on the **web console** (manager and dispatcher) and on the **mobile app** (citizen, with a restored session after restart), and the P1-06 hardening holds (rate limit, CSP, Redis restart). Confirmed on 2 laptops.
> **Result:** ✅ passed 2026-12-06 on Moaz's and Shahd's laptops.

**Seed accounts (local only, password `CityPulse-dev-2026`):**

| Role | Phone |
|---|---|
| MANAGER | `01000000001` |
| DISPATCHER | `01000000002`, `01000000003` |
| WORKER | `01000000004` to `01000000008` |
| CITIZEN (KYC verified) | `01000000009` |
| CITIZEN (unverified) | `01000000010` |

## 0. Before you start
- Docker Desktop running with 8 GB RAM / 4 CPU, at least 15 GB free disk.
- Node 26, Flutter 3.50.1+, `uv`, an Android emulator (API 37) or USB phone, `adb` on PATH.
- PRs #22 and #23 merged (done).

## 1. Fresh clone and wipe old Docker data
The compose project name is fixed (`citypulse`), so a new folder reuses old volumes. Old volumes plus new `make keys` passwords means the services can't log in, so wipe them first.

```bash
cd ~/CityPulse && docker compose down -v --remove-orphans     # your old checkout(s)
cd ~/CityPulse-g1 2>/dev/null && docker compose down -v --remove-orphans; cd ~
docker volume ls | grep citypulse                              # 📤 must print nothing

git clone --branch dev https://github.com/Moaz-Waell/CityPulse.git CityPulse-g2
cd CityPulse-g2
git log --oneline -3                                           # 📤 top commit = #23 (P1-06 docs)
git status --short                                             # 📤 must be empty (.gitattributes, no CRLF churn)
```

## 2. Secrets and local files
```bash
make keys                     # file names only, never values
ls -la infra/secrets          # 📤 every entry is a regular file (first column starts with "-", not "d")
```
Copy the team files from your private folder (outside the repo):
- `fcm-service-account.json` → `infra/secrets/fcm-service-account.json`
- `google-services.json` → `frontend/mobile/android/app/google-services.json`

Laptop A only (native Postgres/Redis already use 5432/6379):
```bash
printf 'POSTGRES_HOST_PORT=55432\nREDIS_HOST_PORT=56379\n' >> .env
```
```bash
git status --short            # 📤 still empty (secrets and .env are ignored)
```

## 3. Start the stack (migrations and seeds run automatically)
```bash
docker compose up -d --build                     # first run ~8–12 min (dlib)
docker compose ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'   # 📤
```
Expected:
- `gateway`, `identity`, `civic`, `emergency`, `worker`, `postgres`, `redis`, `minio` → `running (healthy)`
- `minio-init`, `migrate-identity`, `migrate-civic`, `migrate-emergency`, `seed`, `seed-identity` → `Exited (0)`

If anything is unhealthy or exited non-zero, send `docker compose logs --tail=80 <service>` instead.

## 4. Smoke, database and seed spot checks
```bash
SMOKE_STRICT=1 make smoke                        # 📤 full output, ends with "smoke: done"

docker compose exec postgres psql -U postgres -d identity_db -tAc \
  "select role, count(*) from users group by role order by role"          # 📤 CITIZEN 2, DISPATCHER 2, MANAGER 1, WORKER 5
docker compose exec postgres psql -U postgres -d citypulse_db -tAc \
  "select (select count(*) from civic.categories), (select count(*) from civic.zones), (select count(*) from civic.crews)"   # 📤 5|4|5
docker compose exec postgres psql -U postgres -d citypulse_db -tAc \
  "select schemaname||'.'||tablename from pg_tables where tablename='alembic_version' order by 1"   # 📤 civic.alembic_version, emergency.alembic_version
```

## 5. Worker consumes a test stream
```bash
make test-integration                            # 📤 last 15 lines, must be green (testcontainers, Docker must be running)
docker compose logs --tail=40 worker             # 📤 consumer groups created, no tracebacks
for s in civic.intake kyc.verify emergency.archive notify.outbound; do
  echo "== $s"
  docker compose exec -T redis sh -c "REDISCLI_AUTH=\$(cat /run/secrets/redis_password) redis-cli XINFO GROUPS $s" | head -4
done                                             # 📤 Phase 1: "ERR no such key" for all four is expected
```
In Phase 1 the worker log shows `"consumers": 0` and only the `dlq-trim` timer. No stream handlers exist yet (they arrive with P2-02, P2-03, P3-02 and P4-03), so the streams and groups are not created. For G2 the proof that the worker consumes a stream is the green `make test-integration` run. From Gate G3 on, this loop must list a group for each stream whose handler has been added.

## 6. Login and session over the API (curl)
Tokens stay in shell variables. Never paste a token or the password into chat.
```bash
B=localhost:8080/api/identity
LOGIN=$(curl -s -X POST $B/auth/login -H 'content-type: application/json' \
  -d '{"phone_number":"01000000001","password":"CityPulse-dev-2026"}')
echo "$LOGIN" | python -c "import sys,json; print(sorted(json.load(sys.stdin).keys()))"   # 📤 key names only: access_token, refresh_token, ...
AT=$(echo "$LOGIN" | python -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
RT=$(echo "$LOGIN" | python -c "import sys,json; print(json.load(sys.stdin)['refresh_token'])")

curl -s -o /dev/null -w 'me %{http_code}\n' -H "Authorization: Bearer $AT" $B/me            # 📤 200
curl -s -o /dev/null -w 'jwks %{http_code}\n' $B/.well-known/jwks.json                      # 📤 200
NEW=$(curl -s -X POST $B/auth/refresh -H 'content-type: application/json' -d "{\"refresh_token\":\"$RT\"}")
echo "$NEW" | python -c "import sys,json; print('refresh ok', 'refresh_token' in json.load(sys.stdin))"   # 📤 refresh ok True
curl -s -X POST $B/auth/refresh -H 'content-type: application/json' -d "{\"refresh_token\":\"$RT\"}" \
  | python -c "import sys,json; print(json.load(sys.stdin).get('code'))"                     # 📤 TOKEN_REVOKED (old token reused)
curl -s -X POST $B/auth/login -H 'content-type: application/json' \
  -d '{"phone_number":"01000000001","password":"wrong-password"}' \
  | python -c "import sys,json; print(json.load(sys.stdin).get('code'))"                     # 📤 INVALID_CREDENTIALS
```
If `/me` returns 404, check the path in `docs/api/openapi-identity.json` and use that one.

## 7. P1-06 hardening checks
```bash
# login rate limit: expect 401s, then 429s
sleep 60
for i in $(seq 1 20); do curl -s -o /dev/null -w '%{http_code} ' -X POST localhost:8080/api/identity/auth/login \
  -H 'content-type: application/json' -d '{"phone_number":"01000000001","password":"wrong-password"}'; done; echo   # 📤

# security headers on the console only
curl -sI localhost:8080/ | grep -iE "content-security-policy|x-content-type-options|referrer-policy"   # 📤 3 lines
curl -sI localhost:8080/api/identity/.well-known/jwks.json | grep -ci content-security-policy          # 📤 0

# Redis restart twice
docker compose restart redis && sleep 10 && docker compose ps redis      # 📤 healthy
docker compose restart redis && sleep 10 && docker compose ps redis      # 📤 healthy
SMOKE_STRICT=1 make smoke | tail -2                                      # 📤 still green
```
Wait about a minute after the rate-limit loop before step 8, or the web login will get 429 too.

## 8. Web console login (served by the gateway)
Open `http://localhost:8080/login` in Chrome with DevTools → **Console** open.

| Check | Expected |
|---|---|
| Manager `01000000001` signs in | Lands on `/civic`, map tiles visible, nav shows only manager pages |
| Reload the page (F5) | Still signed in |
| Open `/dispatcher` as manager | Blocked / redirected (wrong role) |
| Logout, then dispatcher `01000000002` signs in | Lands on `/dispatcher` |
| Logout, then citizen `01000000009` signs in | "Please use the mobile app" page |
| Wrong password | Plain-language error, no crash |
| DevTools Console on `/login`, `/civic`, `/triage`, `/dispatcher` | **Zero** CSP violation messages |

📤 Screenshots: manager on `/civic` with the map, dispatcher on `/dispatcher`, and the DevTools Console showing no CSP errors.

Also run the web checks once:
```bash
cd frontend/web && npm ci
npm run lint && npm run typecheck && npm test -- --run && npm run build   # 📤 last lines
cd ../..
```

## 9. Mobile app login (emulator or USB phone)
```bash
cd frontend/mobile
flutter pub get
dart run build_runner build --delete-conflicting-outputs
flutter analyze && flutter test --exclude-tags golden && bash tool/check_layers.sh   # 📤 last lines
cd ../.. && make android-ports && cd frontend/mobile    # emulator/phone running first (adb reverse 8080 + 9000)
flutter run --dart-define-from-file=env/local.json
```

| Check | Expected |
|---|---|
| Citizen `01000000009` signs in | Home with the SOS bar |
| Force-stop the app, reopen it | Session restored, no login screen |
| Sign out | Back to login |
| Citizen `01000000010` (unverified) | Onboarding screen, SOS still opens |
| Worker `01000000004` | Crew screen |
| Manager `01000000001` | "Please use the web console" |
| Wrong password | "Phone number or password is wrong." |

📤 Screenshots: citizen home with SOS bar, the restored session after reopen, worker crew screen.

After testing, check the clone is still clean (generated files must not show up):
```bash
cd ../.. && git status --short                   # 📤 must be empty
```

## 10. Backend checks (one laptop is enough, Moaz)
```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy packages scripts && uv run lint-imports
uv run pytest -q                                 # 📤 last line (pass count)
cd ..
```

## 11. Tag the gate (only after the architect confirms G2)
`protect-main` accepts PRs only, so release through a PR:
```bash
git switch dev && git pull --ff-only
gh pr create --base main --head dev --title "release: Phase 1 (Gate G2)" --body "Gate G2 passed on Moaz + Shahd laptops."
```
Shahd approves and merges it with **Create a merge commit** (not squash). Then:
```bash
git fetch origin && git switch main && git pull --ff-only
git tag -a m3-phase-1 -m "Gate G2 passed" && git push origin m3-phase-1
git switch dev
```

## 12. What to send the architect
Per laptop: steps 1–7 (outputs marked 📤), step 8 + 9 screenshots and check tails. Moaz also: step 10. If one step fails, send that step's output plus `docker compose ps -a` and stop there. Don't fix it on the gate branch.
