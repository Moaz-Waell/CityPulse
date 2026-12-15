# QA 5.4 results: sign-up and e-KYC (P7-03)

**Result: QA 5.4 is NOT MEASURED WITH USERS.** No usability session took place (scope change approved by the architect, 15 Dec 2026). The ASR-03 targets (≥ 85 % first try, < 3 min, ease score) have no measurement and no PASS/FAIL. What was run is an **automated API walkthrough, n = 8 (not a usability study)**: a script made the mobile app's calls through the gateway. It shows how fast the server side of sign-up and e-KYC answers, and that the liveness step rejected a non-live (card-cropped) face in 8/8 attempts, as designed. The protocol and sheet for a real study are ready: [`PROTOCOL.md`](PROTOCOL.md), [`sessions-template.csv`](sessions-template.csv).

> The walkthroughs are named **A1..A8**, never P1..Pn: they are scripted API calls, not people. No tester, session or `sessions.csv` exists. Nothing ran on an emulator or a phone.

## 1. Run header

| | |
|---|---|
| Date (UTC) | 2026-12-15. Batch 1: 10:18:27–10:21:09. **Batch 2 (quoted): 10:44:37–10:47:14** |
| Commit | Batch 1 `a68174f`; **batch 2 `4650300`** (only the labels of the scripts changed in between) |
| Laptop | Demo laptop: Intel i9-11950H, 32 GB RAM, Windows 11 |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB |
| Stack | `docker compose up` defaults: `SMS_PROVIDER=console`, `APP_ENV=local`, `STORAGE_PUBLIC_ENDPOINT=http://localhost:9000`. Batch 1 on the stack of QA 5.5 automated run 2; batch 2 after a `make reset` |
| Walkthrough | `make qa54-auto ARGS="--count 8"` (`tests/qa54/auto_signup.py`, through `http://localhost:8080`) |
| Statistics | `make qa54-stats ARGS="--since <batch start> --automated"` (read-only `SELECT`s on `identity_db`) |
| Graphs | `uv run --with matplotlib python tests/qa54/plot_qa54.py` (newest JSON = batch 2) |
| Numbers | Session list `+2010950000NN`, NN = 01–08, once per batch. Nothing was sent: the console SMS provider only writes the code to the worker log |

Two batches of 8 were run, 16 of 16 completed with 0 errors, and both are reported. Batch 2 was run to produce the JSON label "automated API walkthrough" from the script itself instead of editing batch 1's file.

## 2. The scenario (SAD Table 6.1, ASR-03)

| Part | QA 5.4 | In this test |
|---|---|---|
| Source | A new citizen | **No person.** `auto_signup.py` making the app's API calls |
| Stimulus | Sign up and verify identity once | OTP request → sign-up → home address → KYC upload URLs → 3 presigned `PUT`s → `POST /kyc` (`BLINK`) → status polling |
| Artifact | Mobile onboarding (guided ID overlay, liveness selfie), Onboarding controller, `kyc.verify` background job | Gateway, identity service, worker `kyc.verify`; **not** the mobile app's screens or camera |
| Environment | Normal operation | Local stack, console SMS, nothing else running |
| Response | The citizen is verified without waiting on the slow checks | The pipeline returns a verdict in the background; the walkthrough polls `GET /kyc/status` |
| Response measure | **≥ 85 % first try, < 3 min** | **Not measured with users.** Automated: server and client times of the API path, and the pipeline's verdict |

## 3. Method

- **Walkthrough (`tests/qa54/auto_signup.py`).** For A*n*: `POST /otp/request` (`SIGNUP`) for `+2010950000NN`; the 6-digit code is read from `docker compose logs worker` (the console provider's masked line) and never printed; `POST /signup`; `PUT /me/address` (a Downtown point; the address lookup is skipped); `POST /kyc/upload-urls`; presigned `PUT` of front, back and selfie; `POST /kyc` with `BLINK` completed now; `GET /kyc/status` every 0.5 s until the verdict. OTP requests are 21 s apart (gateway: 3/min per IP).
- **Images.** Front and back = the committed synthetic cards `infra/seed/sample-images/synthetic_id_{front,back}_{1,2,3}.png`, cycled, made JPEG in memory. The repo has **no synthetic face** and `make_demo_card.py` needs a real photo, so the "selfie" is the card's own face box: a non-live, card-cropped image. No image file was written to disk.
- **Statistics (`tests/qa54/kyc_stats.py --automated`).** Read-only `SELECT`s on `identity_db`; only phones starting `+2010950000` (filtered in SQL), numbered A1..An by their first `SIGNUP` OTP. Server sign-up = OTP `created_at` → `kyc_records.submitted_at`; decision = submission → the `KYC_REJECTED` `audit_log` row of that record. No phone, name, user id or National ID leaves the database.
- **Client times** come from `auto_signup.py` on the host's monotonic clock: sign-up = before `POST /otp/request` → after `POST /kyc`; decision = after `POST /kyc` → the first final `GET /kyc/status`.
- **Why an API walkthrough, not the app:** the selfie step needs a live blink (ML Kit eye-open probabilities on camera frames), and the server needs a selfie of the **same** face as the card that is **not a copy** of the card photo (`KYC_SELFIE_COPY_DISTANCE`). No synthetic face exists in the repo, and this laptop has no `citypulse_pixel` (its emulator camera is the physical webcam). See the P7-03 report §1 and §9.

## 4. Results

### ASR-03 targets (citizens)

| Measure | Target | Measured | Pass |
|---|---|---|---|
| First try | ≥ 85 % | **NOT MEASURED WITH USERS** | — |
| Sign-up time | < 3 min | **NOT MEASURED WITH USERS** | — |
| Ease score (median, 1–7) | — | **NOT MEASURED WITH USERS** | — |

### Automated API walkthrough (not comparable to the < 3 min human target)

No PASS/FAIL: these numbers have no target. They contain no human time (reading, typing, capturing).

| Measure | Batch 2 (quoted) | Batch 1 |
|---|---|---|
| Server-side sign-up, OTP request → KYC submitted (median / p90) | **0.9 s** / 1.0 s | 0.9 s / 1.4 s |
| Client-side sign-up, same span (host clock, range) | 1.0–1.3 s | 1.0–1.6 s |
| KYC decision, submitted → verdict (server median / max) | **2.0 s** / 3.7 s | 2.0 s / 3.6 s |
| KYC decision, client polling (range) | 2.0–4.1 s | 2.0–3.6 s |
| Pipeline verdict | Liveness rejected a non-live (card-cropped) face in **8/8** attempts, as designed (`LIVENESS_FAILED`) | same, 8/8 |
| Decision time source | 8/8 from the `KYC_REJECTED` `audit_log` row (none `n/a`) | 8/8 |
| Face match of the first record | not scored (liveness stops the pipeline first) | same |
| Walkthrough errors | 0/8 | 0/8 |

**Timestamp caveat.** The server times come from timestamps written by different requests. In batch 2 some of them are out of order by up to 0.37 s: an OTP marked consumed 0.24 s before it was created (2 rows), and a KYC submission 0.37 s before its account was created (1 row). Read back to back over one connection, the identity and PostgreSQL clocks agreed to under 1 ms, so this is not a fixed offset between containers. Treat the server-side sign-up as "about 1 s (± 0.4 s)". The client-side times use one monotonic clock and agree: 1.0–1.3 s. Neither changes any conclusion here.

Verdict lines as printed:

```text
batch 1 (earlier label): QA 5.4 (automated walkthrough, n=8 (not a usability study)): n=8 first_try=0/8 (0.0%) signup_median=0.9s signup_p90=1.4s under_3min=8/8 decision_median=2.0s
batch 2:                 QA 5.4 (automated API walkthrough, n=8 (not a usability study)): n=8 signup_median=0.9s signup_p90=1.0s decision_median=2.0s liveness_rejected_non_live_face=8/8 (as designed); ASR-03 targets NOT MEASURED WITH USERS
```

Batch 1's line was printed before the labels changed. Its `first_try` field counts the pipeline's verdict on a non-live face. It is not a first-try rate and must not be quoted as one.

Raw data: [`qa54-20261215T104714Z.json`](qa54-20261215T104714Z.json) (batch 2), [`qa54-20261215T102109Z.json`](qa54-20261215T102109Z.json) (batch 1, earlier label).

## 5. Graphs

Drawn from batch 2.

| File | Caption |
|---|---|
| [`graphs/qa54-signup-times.png`](graphs/qa54-signup-times.png) | Server-side sign-up time per API walkthrough (log seconds); no target line, because it is not comparable to the < 3 min human target |
| [`graphs/qa54-pipeline-outcome.png`](graphs/qa54-pipeline-outcome.png) | KYC pipeline outcome: 8/8 reached a verdict; liveness rejected the non-live (card-cropped) face in 8/8, as designed. Not a first-try rate |
| [`graphs/qa54-ease.png`](graphs/qa54-ease.png) | Ease score: NOT MEASURED (no person) |

## 6. Interpretation

- **Background verification keeps the server out of the citizen's way (ADR-002/004, tactic "background processing").** Without human time the API path from OTP request to an accepted KYC submission takes about 1 s, and the verdict follows in about 2 s. A citizen's 3 minutes will be almost all human time: reading the code, typing, the guided captures. The walkthrough cannot say how long that takes.
- **The liveness step did its job.** The "selfie" was cropped from the card itself and is not a live face. All 16 attempts were rejected at the liveness step, the second check after the upload check (architecture §15–§16). Which liveness sub-check fired (no face found, or the selfie-copy guard) is not recorded. The 2.0 s decision is the time to that step; a full verification (OCR, face match) takes longer (§16 measured ≈ 7 s live).
- **R-07 / ADR-014 on synthetic cards** is not tested here: the ID-number step is never reached. P2-02 covers the digit classifier on these cards.
- **Guided overlay tactic (maintain task model, SAD tactic 17)** lives in the app's capture screens, which the API walkthrough skips; it is not evaluated.

### Threats to validity

- **No users.** The ASR-03 measure is about people; none took part. Never quote the API walkthrough as a usability result or as a first-try rate.
- **Non-live input:** the walkthrough cannot reach OCR or face match, so it says nothing about citizens with real IDs and faces.
- **API path only:** no mobile screens, camera, overlay, address lookup (Nominatim) or SMS delivery time; the code was read from the worker log.
- **Timestamp order** on this Docker Desktop VM: up to 0.4 s (see the caveat in §4).
- If the study is run later, its own threats apply: small N, testers who know a team member, synthetic demo cards instead of real IDs, emulator camera, a facilitator reading the OTP. The protocol uses the **local stack with the console SMS provider** only, so no real SMS goes to the session numbers.

## 7. For the M3 PDF

| Scenario | Method | Stimulus | Measure | Target | Result | Pass |
|---|---|---|---|---|---|---|
| QA 5.4 Usability | — | Sign up + e-KYC by citizens | First try / sign-up time / ease | ≥ 85 % / < 3 min / — | **NOT MEASURED WITH USERS** | — |
| (context) | Automated API walkthrough, n = 8 (not a usability study) | App API calls through the gateway, synthetic cards | Server-side sign-up; KYC decision | none (not comparable to the human target) | ≈ 0.9 s; 2.0 s median; liveness rejected a non-live face 8/8, as designed | — |

Graphs: `qa54-signup-times.png`, `qa54-pipeline-outcome.png`. Always say "automated API walkthrough, n=8 (not a usability study)".

## 8. For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| **QA 5.4 row (first-try rate, median sign-up time, ease)** | **not measured with users** — run [`PROTOCOL.md`](PROTOCOL.md) with 5–8 testers, then `make qa54-stats ARGS="--since … --sheet docs/m3/qa/qa54/sessions.csv"` | %, min, 1–7 |
| Server-side sign-up, API walkthrough (no human time) | ≈ 0.9 (± 0.4) | s |
| KYC decision to the liveness step, API walkthrough | 2.0 (median) | s |
| Open item: a synthetic same-identity face pair (or a consenting tester) to exercise OCR and face match without a person in the loop | — | — |
