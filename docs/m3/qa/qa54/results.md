# QA 5.4 results: sign-up and e-KYC (P7-03)

**Result: the ASR-03 citizen measure (≥ 85 % first try, < 3 min, ease score) is NOT MEASURED WITH USERS.** No usability session took place (scope change approved by the architect, 15 Dec 2026). What was measured is the **server side** of sign-up, through an **automated walkthrough, n = 8 (not a usability study)**. It made the mobile app's calls through the gateway: server-side sign-up 0.9 s median and KYC decision 2.0 s median. The pipeline rejected all 8 first tries with `LIVENESS_FAILED`, as expected: the repo has no synthetic face, so the "selfie" was a drawn silhouette. The protocol and the sheet for a real study are ready ([`PROTOCOL.md`](PROTOCOL.md), [`sessions-template.csv`](sessions-template.csv)).

> The walkthroughs are named **A1..A8**, never P1..Pn: they are scripted API calls, not people. No tester, session or `sessions.csv` exists.

## 1. Run header

| | |
|---|---|
| Date (UTC) | 2026-12-15, 10:18:27–10:21:09 (window of `make qa54-stats`) |
| Commit | `a68174f` (walkthrough and statistics scripts as committed) |
| Laptop | Demo laptop: Intel i9-11950H, 32 GB RAM, Windows 11 |
| Docker | Engine 29.10.1, Compose 5.8.1, limits 4 CPU / 7.8 GiB |
| Stack | `docker compose up` defaults: `SMS_PROVIDER=console`, `APP_ENV=local`, `GEOCODER_PROVIDER` unchanged (not called), `STORAGE_PUBLIC_ENDPOINT=http://localhost:9000`. Same stack as QA 5.5 automated run 2, no reset in between |
| Walkthrough | `make qa54-auto ARGS="--count 8"` (`tests/qa54/auto_signup.py`, through `http://localhost:8080`) |
| Statistics | `make qa54-stats ARGS="--since 2026-12-15T10:18:27Z --automated"` (read-only `SELECT`s on `identity_db`) |
| Graphs | `uv run --with matplotlib python tests/qa54/plot_qa54.py` |
| Numbers | Session list `+2010950000NN`, NN = 01–08, each once. Nothing was sent: the console SMS provider only writes the code to the worker log |

One walkthrough batch was run (8 of 8 completed, 0 errors); it is the only data in this folder.

## 2. The scenario (SAD Table 6.1, ASR-03)

| Part | QA 5.4 | In this test |
|---|---|---|
| Source | A new citizen | **No person.** `auto_signup.py` making the app's API calls |
| Stimulus | Sign up and verify identity once | OTP request → sign-up → home address → KYC upload URLs → 3 presigned `PUT`s → `POST /kyc` (`BLINK`) → status polling |
| Artifact | Mobile onboarding (guided ID overlay, liveness selfie), Onboarding controller, `kyc.verify` background job | Gateway, identity service, worker `kyc.verify`; **not** the mobile app's screens or camera |
| Environment | Normal operation | Local stack, console SMS, nothing else running |
| Response | The citizen is verified without waiting on the slow checks | The pipeline returns a verdict in the background; the walkthrough polls `GET /kyc/status` |
| Response measure | **≥ 85 % first try, < 3 min** | Citizen measure: not measured with users. Measured: server-side sign-up time, decision time, pipeline first-try rate on synthetic input |

## 3. Method

- **Walkthrough (`tests/qa54/auto_signup.py`).** For A*n*: `POST /otp/request` (`SIGNUP`) for `+2010950000NN`; the 6-digit code is read from `docker compose logs worker` (the console provider's masked line) and never printed; `POST /signup`; `PUT /me/address` (a Downtown point; the address lookup is skipped); `POST /kyc/upload-urls`; presigned `PUT` of front, back and selfie; `POST /kyc` with `BLINK` completed now; `GET /kyc/status` every 0.5 s until the verdict. OTP requests are 21 s apart (gateway: 3/min per IP).
- **Images.** Front and back = the committed synthetic cards `infra/seed/sample-images/synthetic_id_{front,back}_{1,2,3}.png`, cycled, made JPEG in memory. The repo has **no synthetic face** and `make_demo_card.py` needs a real photo, so the selfie is the card's own face box: a drawn silhouette. No image file was written.
- **Statistics (`tests/qa54/kyc_stats.py`).** Read-only `SELECT`s on `identity_db`; only phones starting `+2010950000` (filtered in SQL), numbered A1..An by their first `SIGNUP` OTP. Sign-up = first OTP → first `kyc_records.submitted_at`; decision = submission → `verified_at`, or the `KYC_REJECTED` `audit_log` row of that record; first try = first record `VERIFIED`; face bucket "match (distance <= 0.6 / stored score >= 0.4)". No phone, name, user id or National ID leaves the database.
- **Why not the app on the emulator:** the selfie step needs a live blink (ML Kit eye-open probabilities on camera frames), and the server needs a selfie of the **same** face as the card that is **not a copy** of the card photo (`KYC_SELFIE_COPY_DISTANCE`). No synthetic face exists in the repo, and this laptop has no `citypulse_pixel` (its emulator camera is the physical webcam). See the P7-03 report §1 and §9.

## 4. Results

| Measure | Target | Measured | Pass |
|---|---|---|---|
| **First try ≥ 85 % (citizens)** | ≥ 85 % | **NOT MEASURED WITH USERS** | — |
| **Sign-up < 3 min (citizens)** | < 3 min | **NOT MEASURED WITH USERS** | — |
| **Ease score (citizens)** | (median, 1–7) | **NOT MEASURED WITH USERS** | — |
| Server-side sign-up time (first OTP → KYC submitted), automated | (context) | median **0.9 s**, p90 1.4 s, 8 of 8 < 3 min | — |
| KYC decision time (submitted → verdict), automated | (context; §16 "≈ 7 s live") | median **2.0 s**, max 3.6 s | — |
| Pipeline first try on synthetic input (no real face) | (not ASR-03) | **0 of 8** `VERIFIED`; 8 × `LIVENESS_FAILED` | — |
| Decision time source | — | 8 of 8 from the `KYC_REJECTED` `audit_log` row (none `n/a`) | — |
| Face match, first record | — | 8 × not scored (liveness fails before the face step) | — |
| Walkthrough errors | 0 | 0 of 8 | ✅ |

Verdict line as printed:

```text
QA 5.4 (automated walkthrough, n=8 (not a usability study)): n=8 first_try=0/8 (0.0%) signup_median=0.9s signup_p90=1.4s under_3min=8/8 decision_median=2.0s
```

Per walkthrough (client side, from `auto_signup.py`): every A*n* ended `REJECTED` / `LIVENESS_FAILED`, client sign-up 1.0–1.6 s, client decision 2.0–3.6 s. Raw data: [`qa54-20261215T102109Z.json`](qa54-20261215T102109Z.json).

## 5. Graphs

| File | Caption |
|---|---|
| [`graphs/qa54-signup-times.png`](graphs/qa54-signup-times.png) | Server-side sign-up time per automated walkthrough (log scale, seconds), 3 min line, first-try outcome on each bar |
| [`graphs/qa54-first-try.png`](graphs/qa54-first-try.png) | Pipeline first-try rate on synthetic input (0 of 8) and share under 3 min (8 of 8); the 85 % line is the ASR-03 target for users |
| [`graphs/qa54-ease.png`](graphs/qa54-ease.png) | Ease score: NOT MEASURED (no person) |

## 6. Interpretation

- **Background verification keeps the sign-up path short (ADR-002/004, tactic "background processing").** The server needs under 1 s from the first OTP to an accepted KYC submission when no human time is involved, and the verdict follows in about 2 s. A citizen's 3 minutes will be almost all human time: typing, reading the code, the guided captures. The server is not the bottleneck.
- **The rejection is the pipeline doing its job.** The selfie was a drawn silhouette cropped from the card itself, and all 8 were rejected at the liveness step (the second check, after the upload check; architecture §15–§16). Which liveness sub-check fired (no face found, or the selfie-copy guard) is not recorded and cannot be checked now: the logs went with the final reset. The 2.0 s decision is the time to that failing step; a full verification (OCR, face match) takes longer (§16 measured ≈ 7 s live).
- **R-07 / ADR-014 on synthetic cards** is not tested here: the ID-number step was never reached (liveness fails first). P2-02 covers the digit classifier on these cards.
- **Guided overlay tactic (maintain task model, SAD tactic 17)** lives in the app's capture screens, which the walkthrough skips; it is not evaluated.

### Threats to validity

- **No users.** The ASR-03 measure (first try, < 3 min, ease) is about people; none took part. The automated numbers must never be quoted as a usability result.
- **Synthetic input without a face**: the pipeline first-try rate (0 %) says nothing about citizens with real IDs and faces.
- **API path only**: no mobile screens, camera, overlay, address lookup (Nominatim) or SMS delivery time; the code was read from the worker log.
- If the study is run later, its own threats apply: small N, testers who know a team member, synthetic demo cards instead of real IDs, emulator camera, a facilitator reading the OTP. The protocol uses the **local stack with the console SMS provider** only, so no real SMS goes to the session numbers.

## 7. For the M3 PDF

| Scenario | Method | Stimulus | Measure | Target | Result | Pass |
|---|---|---|---|---|---|---|
| QA 5.4 Usability | Automated walkthrough, n = 8 (not a usability study): app API calls through the gateway, synthetic cards | Sign up + e-KYC | First try (citizens) | ≥ 85 % | **NOT MEASURED WITH USERS** | — |
| | | | Sign-up time (citizens) | < 3 min | **NOT MEASURED WITH USERS** | — |
| | | | Server-side sign-up time | — | 0.9 s median | — |
| | | | KYC decision time | — | 2.0 s median | — |
| | | | Pipeline first try (synthetic, no face) | — | 0 / 8 (`LIVENESS_FAILED`) | — |

Graphs: `qa54-signup-times.png`, `qa54-first-try.png`. Always say "automated walkthrough, n=8 (not a usability study)".

## 8. For M4 (ATAM)

| Number | Value | Unit |
|---|---|---|
| Server-side sign-up (first OTP → KYC submitted), automated | 0.9 (median), 1.4 (p90) | s |
| KYC decision time to the failing liveness step, automated | 2.0 (median), 3.6 (max) | s |
| **Open item: first-try rate with users (QA 5.4 row)** | **not measured** — run [`PROTOCOL.md`](PROTOCOL.md) with 5–8 testers, then `make qa54-stats ARGS="--since … --sheet docs/m3/qa/qa54/sessions.csv"` | % |
| **Open item: median sign-up time with users** | **not measured** | min |
| **Open item: ease score median** | **not measured** | 1–7 |
| Open item: a synthetic same-identity face pair (or a consenting tester) to measure the full pipeline (OCR + face match) without a person in the loop | — | — |
