# P7-03 — Completion Report

| Field | Value |
|---|---|
| Task | P7-03 — QA 5.5 timed modifiability under load + QA 5.4 usability (scope changed: automated runs only) |
| Member | Moaz Wael |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `feat/P7-03-qa55-qa54` @ `a2ee7a8` (only report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/78 |
| Up to date with `origin/dev` at | `9e884d9` (P7-04 #77; `dev` did not move during the task) |
| Overall status | ⚠️ Complete with open issues: every automated part done and passing; the two human measures are **NOT MEASURED** by decision (§1, §6) |

## 1. Summary
- **Scope change (architect, 15 Dec 2026): no human runs.** The task was first built for a person-operated QA 5.5 and facilitated QA 5.4 sessions. The architect then decided that the agent finishes everything with automated runs, and that every automated result is labelled as automated and never presented as a human or tester measurement (architect's decision of 15 Dec 2026). Reason: no human operator or testers were available within the Phase 7 time box. The automated runs measure the system-side responses of QA 5.5 and the KYC pipeline. Human task time and the citizen first-try rate are deferred to M4. As a result, **QA 5.5 human operator time** and the **QA 5.4 citizen measure (≥ 85 % first try, < 3 min, ease)** are reported as NOT MEASURED, with open items in "For M4".
- **QA 5.5:** `make qa55` (observer + runner + graphs). One API rehearsal and **two automated console runs (Playwright)** during 300 reports/min all PASS. The citizen saw the new category **48 s and 23 s** after creation (limit 60 s). **0 restarts** over 14 containers, **100 % availability, 0 lost**, intake p95 **7.7/8.1/7.9 ms** and **8.5/9.7/8.1 ms** before/during/after GO. The report in the new category was `ACCEPTED`, then assigned from the console.
- **QA 5.4: NOT MEASURED WITH USERS.** `make qa54-stats` (read-only SQL) plus `plot_qa54.py`. Because of the scope change there is also `make qa54-auto`, an **automated API walkthrough, n = 8 (not a usability study)** that makes the app's calls through the gateway; no emulator or phone was used. Under "Automated API walkthrough (not comparable to the < 3 min human target)", with no PASS/FAIL against ASR-03: server-side sign-up **0.9 s** median (± 0.4 s, §5 #7) and KYC decision **2.0 s** median. Liveness rejected a non-live (card-cropped) face in **8/8** attempts, as designed. Two batches of 8 were run; batch 2 carries the final labels. `PROTOCOL.md` and `sessions-template.csv` are ready for a real study; no `sessions.csv` was created.
- **Two decisions by Moaz during the task:**
  - (a) The console login used the **public local seed password**, exported in the shell for the QA 5.5 runs and API walkthrough batch 1, because the agent cannot read the private value in `.env`. The stack was reset afterwards with the private value.
  - (b) QA 5.4 runs **through the API, without the emulator camera** (§5 #1).
- QA 5.5 automated run 1 ran with the `--auto-go` change uncommitted (`c8ea7d5` + that change; it only sets the GO trigger); run 2 ran at the committed SHA `a68174f`.
- All evidence passes the AC5 grep (`CLEAN`). No token, phone number, presigned URL, OTP or container id is written.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `tests/qa55/observer.py` | created | R1: logins before k6, container snapshots (30 s), k6-start countdown, GO (Enter / `--api-mode` / `--auto-go`), polling of the new objects, Nour's report, assignment wait, 429 records, exact intake p95 per window from k6's per-request file, verdict, JSON |
| `tests/qa55/run_qa55.sh` | created | R2: smoke, signing-endpoint check (running `civic`/`worker` and Compose value), observer + `run-qa52.sh … --timeseries --evidence` with `QA52_EVIDENCE_DIR=docs/m3/qa/qa55/load` |
| `tests/qa55/plot_qa55.py` | created | R3: timeline per run over throughput + latency; restart table for all runs |
| `tests/qa55/README.md` | created | How to run |
| `tests/qa54/kyc_stats.py` | created | R5: read-only SQL; testers = `+2010950000NN` phones (filtered in SQL), numbered by first `SIGNUP` OTP; `--sheet`, `--dry-run`, `--automated` (A1..An) |
| `tests/qa54/plot_qa54.py` | created | R6: sign-up times (log seconds), first-try rate (sessions only), pipeline outcome (API walkthrough, no first-try rate), ease (NOT MEASURED for automated data) |
| `tests/qa54/auto_signup.py` | created | Scope change: automated API walkthrough (no emulator) |
| `tests/qa54/README.md` | created | How to run |
| `Makefile` | edited | `qa55`, `qa54-stats`, `qa54-auto` at the end of the test block, each with `require-local-stack`. Only `qa55` has `$(WITH_SEED_PASSWORD)`: the others do not sign in as a seeded user |
| `docs/m3/qa/qa55/**` | created | 3 run JSON files, `load/` (QA 5.2 series, events, JSON, `runs.md` of these loads), 4 graphs, `results.md` |
| `docs/m3/qa/qa54/**` | created | `PROTOCOL.md`, `sessions-template.csv`, `qa54-20261215T102109Z.json`, 3 graphs, `results.md` |
| `docs/m3/reports/P7-03_REPORT.md` | created | This report |

### Out-of-scope edits
| Path | Why it was necessary |
|---|---|
| `tests/qa54/auto_signup.py` | Not in the task's §3.1 list; asked for by the scope change ("tests/ only, no product code") |

No file in `frontend/`, `tests/load/`, `tests/resilience/`, `infra/`, `README.md`, `docs/diagrams/` or any protected doc was touched. `docs/m3/qa/qa52/` is unchanged (the load evidence went to `qa55/load/`).

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | ruff check + format: `All checks passed!`, `7 files already formatted`; `bash -n` OK; both plot scripts run from committed data (§4) |
| AC2 | ✅ | Rehearsal `QA 5.5 (rehearsal, --api-mode): PASS …` (§4) |
| AC3 | ⚠️ scope change | Two **automated console runs (Playwright)**, not human runs: both PASS, restarts = 0 per container (`qa55-restarts.png`). Human operator time NOT MEASURED |
| AC4 | ⚠️ scope change | No sessions (decision). `PROTOCOL.md` + `sessions-template.csv` committed; automated API walkthrough n = 8 (two batches) with JSON, graphs, `results.md`; no `sessions.csv` |
| AC5 | ✅ | `CLEAN` |
| AC6 | ✅ | PR #78 on `a2ee7a8` (and earlier on `396ee1b`): `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4) |

## 4. Verification commands — real results
```text
$ cd backend && uv run ruff check ../tests/qa55 ../tests/qa54 && uv run ruff format --check ../tests/qa55 ../tests/qa54
All checks passed!
7 files already formatted
$ bash -n tests/qa55/run_qa55.sh            → OK

$ printf 'reset\n' | make reset && make smoke && make qa55 ARGS="--api-mode"      (rehearsal, 09:31 UTC)
QA 5.5 (rehearsal, --api-mode): PASS — human_total=21s dept→citizen_visible=55s category→citizen_visible=50s report=ACCEPTED assign=done restarts=0 availability=100% lost=0 intake_p95_before/during/after=8.7ms/8.1ms/7.9ms
QA 5.2: PASS — sent=3001 final=3001 lost=0 extra=0 failed=0 queued_left=0 dup_tickets=0 step_failed=0 availability=100% drain_s=0.3

$ printf 'reset\n' | make reset && make smoke && make qa55 ARGS="--auto-go"       (automated run 1, 09:56 UTC; console steps by Playwright)
QA 5.5 (automated console run (Playwright)): PASS — steps_total=31s dept→citizen_visible=54s category→citizen_visible=48s report=ACCEPTED assign=done restarts=0 availability=100% lost=0 intake_p95_before/during/after=7.7ms/8.1ms/7.9ms
QA 5.2: PASS — sent=3001 final=3001 lost=0 … availability=100% drain_s=0.3

$ printf 'reset\n' | make reset && make smoke && make qa55 ARGS="--auto-go"       (automated run 2, 10:08 UTC)
QA 5.5 (automated console run (Playwright)): PASS — steps_total=30s dept→citizen_visible=25s category→citizen_visible=23s report=ACCEPTED assign=done restarts=0 availability=100% lost=0 intake_p95_before/during/after=8.5ms/9.7ms/8.1ms
QA 5.2: PASS — sent=3001 final=3001 lost=0 … availability=100% drain_s=0.5

$ make qa54-auto ARGS="--count 8"           (same stack, no reset, 10:18 UTC)
A1..A8: REJECTED LIVENESS_FAILED, client sign-up 1.0–1.6 s, client decision 2.0–3.6 s · done: 8 completed, 0 errors
$ make qa54-stats ARGS="--since 2026-12-15T10:18:27Z --automated"
QA 5.4 (automated walkthrough, n=8 (not a usability study)): n=8 first_try=0/8 (0.0%) signup_median=0.9s signup_p90=1.4s under_3min=8/8 decision_median=2.0s
   (batch 1, printed before the labels changed; its first_try is the pipeline verdict on a non-live face, not a first-try rate)

$ printf 'reset\n' | make reset && make qa54-auto ARGS="--count 8"     (batch 2, 10:44 UTC, private seed password, commit 4650300)
A1..A8: REJECTED LIVENESS_FAILED, client sign-up 1.0–1.3 s, client decision 2.0–4.1 s · done: 8 completed, 0 errors
$ make qa54-stats ARGS="--since 2026-12-15T10:44:37Z --automated"
QA 5.4 (automated API walkthrough, n=8 (not a usability study)): n=8 signup_median=0.9s signup_p90=1.0s decision_median=2.0s liveness_rejected_non_live_face=8/8 (as designed); ASR-03 targets NOT MEASURED WITH USERS

$ uv run --with matplotlib python tests/qa55/plot_qa55.py   → 3 timelines + qa55-restarts.png
$ uv run --with matplotlib python tests/qa54/plot_qa54.py   → qa54-signup-times.png, qa54-pipeline-outcome.png, qa54-ease.png (batch 2; the batch 1 qa54-first-try.png was removed)
$ grep -rnE '\+20[0-9]{9,}|eyJ[A-Za-z0-9_-]{10,}|X-Amz-|[0-9]{14}' docs/m3/qa/qa55 docs/m3/qa/qa54 || echo CLEAN
CLEAN
```

Not run: `make qa54-stats --sheet …` (no sessions, by decision). The two `make qa55` human runs were replaced by the `--auto-go` runs.

**PR CI** (PR #78): on `396ee1b` (first push) `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅; on `a2ee7a8` (review follow-up: API walkthrough labels, batch 2, scope-change reason) `agent-docs` ✅ (7 s) · `protected-docs` ✅ (6 s) · `no-ai-attribution` ✅ (9 s), PR text edited to the same wording before that check. `backend`, `web`, `mobile` and `tokens` did not run (no files of theirs changed; `tests/qa5x` and the `Makefile` are outside their paths). The outside app Graphify was skipped. The last push adds only this report update.

### 4b. Live checks
All runs above were live on the local stack on Moaz's demo laptop (i9-11950H, 32 GB, Docker 4 CPU / 7.8 GiB). No proxy needed.

| Check | Result |
|---|---|
| Worker `StartedAt` unchanged after `run-qa52.sh`'s final `up --no-deps worker` | ✅ all 3 runs (`restarts` table) |
| `docs/m3/qa/qa52/` untouched by `--evidence` | ✅ `git status` clean there |
| Gateway `429` seen by the observer | 0 in all runs |
| Stack restored to the private seed password afterwards | ✅ plain `make reset` (no override), `make smoke` → `smoke: done`; Compose no longer resolves the default |
| Generated card / face files | **None written to disk**: the walkthrough converts the committed synthetic cards in memory; `make_demo_card.py` was never run. The uploaded images (synthetic cards and the card-cropped face) existed only in MinIO `kyc-private`; each batch's were removed by the `make reset` after it (the last at about 10:50 UTC, private seed password, `make smoke` → `smoke: done`) |

**`local/kyc-demo/` is not empty.** It still holds 8 files that were there before this task. The agent did not create, open or delete them:

| Name | Type |
|---|---|
| `P6_WRAPUP_DOCS.md` | UTF-8 text (Markdown) |
| `demo_back.png` | PNG image |
| `demo_front.png` | PNG image |
| `kyc_live.py` | Python script |
| `me.jpeg` | JPEG image, 1054×1102 |
| `national_id.txt` | ASCII text, 14 bytes |
| `selfie.jpeg` | JPEG image, 2464×3280 |
| `signup_citizen.py` | Python script |

`national_id.txt` is the number `make security` reads (CLAUDE.md §8). The two JPEG files look like a person's photos used for the P2-02 demo card. **Moaz decides** whether to keep them (§7).

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | The QA 5.4 walkthrough on `citypulse_pixel` via adb (emulator), as first specified, cannot run unattended | The app's selfie needs a live blink (ML Kit eye-open probability on camera frames). The server needs a selfie of the same face as the card that is not a copy of it. The repo has no synthetic face, and this laptop has no `citypulse_pixel` (only `Medium_Phone`, camera = physical webcam) | Asked Moaz; chose the API walkthrough (same calls, committed cards, card-cropped face as selfie), labelled as such |
| 2 | Playwright could not sign in as Mona | The private `SEED_USER_PASSWORD` in `.env` is unreadable for the agent (secret guard) | Moaz chose: export the public local default for these runs on the local stack only; one plain `make reset` afterwards restores the private value |
| 3 | `--evidence` would write into P7-02's `qa52/` folder | `run-qa52.sh` default | `QA52_EVIDENCE_DIR=docs/m3/qa/qa55/load` (already read at `run-qa52.sh:36`; `tests/load/**` unchanged) |
| 4 | Python edits on Windows left CRLF in the working copy | `write_text` uses CRLF on Windows | Working copies re-checked out from the LF commits; later writes use `newline="\n"` |
| 5 | First graphs: cut titles, overlapping labels, sub-second bars on a minutes axis | Layout | Two-line titles, log seconds axis, two-line table headers |
| 6 | Docker Desktop was not running at the start | — | Started it; stack came up healthy |
| 7 | QA 5.4 server-side times (0.2–1.0 s per row) shorter than the client's span, and three rows out of order (OTP consumed 0.24 s before created ×2; KYC submitted 0.37 s before the account was created ×1) | Not found. Identity and PostgreSQL clocks agree to < 1 ms read back to back over one connection, so not a fixed offset; timestamps written by different requests on this Docker Desktop VM can be out of order by up to ~0.4 s | Reported as "about 1 s (± 0.4 s)" with the client-side times next to it (`qa54/results.md` §4); no conclusion depends on it |
| 8 | The PR review asked for API-walkthrough labels in the JSON | Batch 1's JSON was written before the label change | A second batch of 8 (`4650300`) after `make reset`; batch 1 kept and reported, never edited |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **QA 5.5 human operator time not measured** | The "< 2 h" part of QA 5.5 has no human evidence | Run `make qa55` with a person (stopwatch, Enter at GO); M4 open item |
| 2 | **QA 5.4 citizen measure not measured with users** | ASR-03 (≥ 85 % first try, < 3 min, ease) unproven | Run `PROTOCOL.md` with 5–8 testers; M4 open item |
| 3 | The automated API walkthrough never reaches OCR or face match | The pipeline's success path is not exercised by it | A synthetic same-identity face pair, or a consenting tester |
| 4 | Two QA 5.5 runs, not three (§22.2 repeat rule) | Smaller sample | The scope change asked for two |
| 5 | Run 1 was made with the `--auto-go` change still uncommitted (`c8ea7d5` + changes, recorded in its JSON); run 2 is clean (`a68174f`) | None on the numbers; the change was the GO trigger only | — |
| 6 | The rehearsal's verdict line says `human_total` (written before `--auto-go` existed); its JSON field `human_total_s` is the API script's time | Could be misread | `results.md` says so; quote only the automated runs |
| 7 | `local/kyc-demo/` holds 8 older files, including personal photos | Not created by this task | Moaz to review (§7) |
| 8 | Sub-second timestamp order on Docker Desktop (§5 #7) | Server-side sign-up ± 0.4 s; other evidence that subtracts DB timestamps of different requests may carry the same error | Check on Linux / a second laptop in M4 |

## 7. Manual human steps needed
- [ ] Moaz: review `local/kyc-demo/` (8 older files in §4b) and delete the photos if they are no longer needed.
- [ ] Optional, for M4: one `make qa55` with a person, and the QA 5.4 sessions from `PROTOCOL.md`.
- [ ] Shahd: review and merge.

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes: no change (scripts use existing routes only)
- [x] `uv run lint-imports`: not affected (no package code changed)
- [x] No secrets or PII in code, logs, fixtures or commits (AC5 `CLEAN`; the public local seed default already appears in `client.py`)
- [x] OpenAPI: no route changed
- [x] Design System: no UI work
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by the member's own git identity

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| **Record the P7-03 scope change** in the Phase 7 wrap-up: QA 5.5 and QA 5.4 evidence is automated; the human measures stay open for M4 | Architect decision of 15 Dec 2026; §22.5 still describes a person and sessions | `architecture.md` §22.5, design-change log |
| **Face-match bucket:** the task said "≥ 0.6 / < 0.6" on `face_match_score`, but that column stores `1 - distance` (`identity/domain/kyc.py:86-88`), and 0.6 is a **distance** limit: `FACE_DISTANCE_THRESHOLD` at `identity/domain/kyc.py:61`, applied at `worker/identity/kyc/pipeline.py:138` (`distance > FACE_DISTANCE_THRESHOLD` → `FACE_MISMATCH`). Built as "match (distance <= 0.6 / stored score >= 0.4)" (approved by Moaz) | Wording in the task / §22.5 | `docs/m3/tasks/P7-03.md`, architecture §22.5 |
| **QA 5.4 sessions use the local stack with the console SMS provider only**, not `make demo` with the gateway phone (approved by Moaz) | Session numbers `+2010950000NN` might be real numbers (P7-08 §9); `qa54-stats` refuses a demo stack | architecture §22.5 |
| Dedup cannot merge the observer's report with a k6 report: the 30 m match filters `category_id` (`civic/adapters/geo_queries.py:28`), and k6 fixes its category list in `setup()` before GO | Answers the "≥ 100 m from k6 points" condition without a second rule | none (note) |
| A **synthetic same-identity face set** (two images, not copies) for automated e-KYC success-path tests | Without it no automated run can reach OCR or face match | `infra/seed/sample-images`, ADR-014 test notes |

## 10. Notes for the next task / reviewer
- A human `make qa55` run: sign the console in first, then run `make qa55`, press Enter as the stopwatch starts. Its verdict prints `human_total`; automated runs print `steps_total`.
- `make qa54-stats` without `--automated` numbers people P1..Pn (session order); with it, A1..An.
- Observation from automated run 1: the observer saw the crew member about 1 s before the agent's "Add worker" click had returned. Playwright tool timestamps are written after each action completes, so they are not exact event times. The observer's API timestamps are the measurement.
- `.playwright-mcp/` (browser snapshots) is gitignored; nothing from it was committed.
