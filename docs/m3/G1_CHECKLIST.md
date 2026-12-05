# Gate G1 — Phase 0 clean-clone check (2 laptops)

> **Who:** Moaz (laptop A) + one other member, ideally Shahd (laptop B). Both run every step and send the outputs marked 📤 to the architect.
> **Shell:** Git Bash on Windows (not PowerShell) unless a step says otherwise. No `make`? Run the script it wraps: `make smoke` = `bash infra/scripts/smoke.sh`, `make keys` = `bash infra/scripts/gen-keys.sh` (or `pwsh -File infra/scripts/gen-keys.ps1`).
> **Pass condition (tracker G1):** on a clean clone of `dev` after the wrap-up PR: all containers healthy, `SMOKE_STRICT=1 make smoke` green (3 × 200 through the gateway), web `/_kit` and mobile `/dev/kit` run, on 2 laptops.

## Windows shells (learned in G1, 5 Dec)
| Checklist line | PowerShell 7 (`pwsh`) | Windows PowerShell 5.1 | Git Bash / MSYS2 |
|---|---|---|---|
| `make keys` | `pwsh -File infra/scripts/gen-keys.ps1` | same | `bash infra/scripts/gen-keys.sh` |
| `make smoke` | `$env:SMOKE_STRICT="1"; bash infra/scripts/smoke.sh` | same | `SMOKE_STRICT=1 bash infra/scripts/smoke.sh` |
| `make android-ports` | `adb reverse tcp:8080 tcp:8080; adb reverse tcp:9000 tcp:9000` | same | `bash infra/scripts/android-ports.sh` |
| `printf '…' >> .env` | `Add-Content .env "POSTGRES_HOST_PORT=55432"` | same | as written |
| `a && b` | works | use `a; b` | works |
| paths | `C:\Users\…` | same | `/c/Users/…` |

Android SDK needs **platform 37, NDK 28.2.13676358, build-tools 36+** installed in SDK Manager before the first `flutter run` (Gradle's auto-download fails on Windows Temp). Never run `flutter create .`.

## 0. Before you start (once)
- Docker Desktop running, 8 GB RAM / 4 CPU for Docker, **≥ 15 GB free disk** (the worker image compiles dlib, ~5–6 min the first time).
- Node 26 (`node -v`), Flutter 3.50.1+ (`flutter --version`), Android emulator or USB phone, `adb` on PATH.
- Android NDK `28.2.13676358` and platform `android-37` installed (P0-05 report §7).
- Blocker #10 closed (section 7 below) **before** you copy the Firebase/SMS files.

## 1. Fresh clone + wipe old Docker data
The compose project name is fixed (`name: citypulse`), so a new folder **reuses the old volumes**. Old volumes + new `make keys` passwords = services cannot log in. Wipe them first.

```bash
# in your OLD checkout, if you have one (keeps nothing):
cd ~/path/to/old/CityPulse && docker compose down -v --remove-orphans
# or from anywhere:
docker volume rm citypulse_pgdata citypulse_redisdata citypulse_miniodata 2>/dev/null; true

cd ~ && git clone --branch dev https://github.com/Moaz-Waell/CityPulse.git CityPulse-g1
cd CityPulse-g1
git log --oneline -3          # 📤 top commit must be the P0 wrap-up merge
```

## 2. Secrets and local files
```bash
make keys                     # creates infra/secrets/* (prints names only, never values)
ls infra/secrets              # 📤 file names only
```
Then copy the team files (from `citypulse-secrets.txt` storage, **outside** the repo; use the regenerated FCM key from step 7):

| File | Copy to | Needed for G1? |
|---|---|---|
| `fcm-service-account.json` (new key) | `infra/secrets/fcm-service-account.json` (overwrite the `{}` placeholder) | No (local uses `PUSH_PROVIDER=log`); copy it anyway so the path is tested |
| `google-services.json` | `frontend/mobile/android/app/google-services.json` | No (app builds without it); copy it to test the "with Firebase" build |

Only if a native PostgreSQL/Redis already uses 5432/6379 on your laptop (Moaz: yes):
```bash
printf 'POSTGRES_HOST_PORT=55432\nREDIS_HOST_PORT=56379\n' >> .env
```
Check nothing secret is tracked:
```bash
git status --short                                   # 📤 must be empty
git check-ignore -v infra/secrets/fcm-service-account.json frontend/mobile/android/app/google-services.json .env
```

## 3. Start the stack
```bash
docker compose up -d --build                          # first run ~8–12 min (dlib)
docker compose ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Health}}'   # 📤
```
Expected: `gateway`, `identity`, `civic`, `emergency`, `worker`, `postgres`, `redis`, `minio` → `running` + `healthy`; `minio-init` → `exited` (code 0). The `migrate-*` and `seed` jobs are in the `migrations` profile and **do not start yet** (Phase 1).

If anything is not healthy:
```bash
docker compose logs --tail=80 <service>               # 📤 send this instead
```

## 4. Smoke test
```bash
SMOKE_STRICT=1 make smoke                             # 📤 full output; must end with "smoke: done"
curl -s localhost:8080/api/civic/nope                 # 📤 must be problem+json with "code": "NOT_FOUND"
curl -s -o /dev/null -w '%{http_code}\n' localhost:8080/api/emergency/openapi.json   # 200
```
Worker and storage spot checks:
```bash
docker compose exec worker python -m worker.healthcheck && echo WORKER_OK          # 📤
docker compose exec worker python -c "import cv2, face_recognition_models, face_recognition, pytesseract; print('CV_OK', cv2.__version__)"   # 📤
docker compose exec worker tesseract --list-langs                                  # 📤 must list ara + eng
docker compose exec postgres psql -U postgres -tAc "select datname from pg_database where datname like '%_db' order by 1"   # 📤 citypulse_db, identity_db
```

## 5. Web console `/_kit`
```bash
cd frontend/web
npm ci
npm run lint && npm run typecheck && npm test -- --run && npm run build   # 📤 last lines
npm run dev                                           # http://localhost:5173/_kit
```
📤 Screenshots: `/_kit` in light **and** dark (header toggle). Check: receipt badges now look calm in dark mode (tokens v1.1), map shows Cairo with "© OpenStreetMap contributors". Stop with Ctrl+C, then `cd ../..`.

## 6. Mobile `/dev/kit`
```bash
cd frontend/mobile
flutter pub get
dart run build_runner build --delete-conflicting-outputs
flutter analyze && flutter test --exclude-tags golden && bash tool/check_layers.sh   # 📤 last lines
cd ../.. && make android-ports && cd frontend/mobile   # emulator/USB phone running first
flutter run --dart-define-from-file=env/local.json
```
In the app: stub login screen → **Dev kit** (debug builds only). 📤 Screenshots: `/dev/kit` light + dark, and the map tab (the first debug map render can take ~30 s).

Laptop A only — the golden files changed with tokens v1.1 (receipt badges, dark):
```bash
flutter test --update-goldens --tags golden
git -C ../.. status --short        # expect test/.../goldens/cp_status_badge_dark.png
```
Commit that PNG on a small branch (`chore/G1-goldens`) and open a PR — it is a test asset, not a protected doc.

## 7. Blocker #10 — rotate the two exposed credentials (Moaz, before step 2 on both laptops)
1. **FCM key `a127adca…`:** Google Cloud console → project `citypulse-18e16` → IAM & Admin → Service accounts → `firebase-adminsdk-…` → **Keys** → delete key `a127adca…`. Then Firebase console → Project settings → Service accounts → **Generate new private key** → save as `fcm-service-account.json` in your private folder (never in the repo, never in chat).
2. **SMS Gateway password:** in the SMS Gateway for Android app, reset/regenerate the cloud-server credentials (Settings → Cloud server; if there is no reset button, sign out of the cloud server and register again to get a new username/password). Put the new values in `citypulse-secrets.txt`.
3. Re-share the updated `citypulse-secrets.txt` + new JSON offline (USB / in person / private 1-to-1).
4. 📤 Send only: "old FCM key deleted: yes", "new key id starts with: xxxx" (first 4 chars), "SMS password regenerated: yes".
5. Optional live check later (P2-03), not needed for G1.

## 8. GitHub settings (Moaz, once)
Settings → Rules → `protect-dev` and `protect-main` → required status checks: **`agent-docs` and `protected-docs` only**. Keep `backend`, `web`, `mobile`, `tokens` as informational: they use path filters and never report on PRs outside their paths, so making them required blocks docs PRs (blocker #12).

## 9. Tag the gate (after the architect confirms G1)
```bash
git switch main && git pull --ff-only
git merge --no-ff origin/dev -m "release: Phase 0 (Gate G1) [m3-phase-0]"
git push origin main
git tag -a m3-phase-0 -m "Gate G1 passed" && git push origin m3-phase-0
```
(If `protect-main` only accepts PRs: `gh pr create --base main --head dev --title "release: Phase 0 (Gate G1)" --body "Gate G1 passed"` and merge it with **Create a merge commit**, then tag.)

## 10. What to send the architect
Per laptop: steps 1 (git log), 2 (ls + status), 3 (ps table), 4 (smoke + spot checks), 5 + 6 (check output tails + 4 screenshots). Moaz also: step 7 confirmation and step 8 done.
