# QA 5.4 — sign-up usability sessions (P7-03)

Facilitated sessions in which testers P1..Pn create an account and pass e-KYC with a synthetic demo card. Protocol: `docs/m3/qa/qa54/PROTOCOL.md` (followed word for word). Contract: `docs/project/architecture.md` §22.5; evidence: `docs/m3/qa/qa54/`.

| File | What it does |
|---|---|
| `kyc_stats.py` | `make qa54-stats`: read-only `SELECT`s on `identity_db` (`docker compose exec -T postgres psql`, read-only transaction). Testers = phones `+2010950000NN` with a `SIGNUP` OTP in the window, P1..Pn by first OTP time. Sign-up duration, decision time, first-try outcome, record count, rejection reasons, face-match bucket; merges `sessions.csv` by pseudonym; writes `qa54-<stamp>.json` |
| `auto_signup.py` | `make qa54-auto ARGS="--count 8"`: **automated API walkthrough, not a usability study.** The app's API calls through the gateway for `+2010950000NN` (OTP code read from the worker log, never printed), committed synthetic cards, a silhouette as selfie (no synthetic face exists), until the KYC verdict. Images stay in memory |
| `plot_qa54.py` | `qa54-signup-times.png`, `qa54-first-try.png`, `qa54-ease.png` from the newest JSON |

## Run

```bash
make qa54-stats ARGS="--since 2026-12-16T09:00:00Z --sheet docs/m3/qa/qa54/sessions.csv"
make qa54-auto ARGS="--count 8"                                    # automated API walkthrough
make qa54-stats ARGS="--since <its start> --automated"            # labels it A1..An, never P1..Pn
make qa54-stats ARGS="--since 2026-12-16T09:00:00Z --dry-run"     # check between sessions, no file
uv run --with matplotlib python tests/qa54/plot_qa54.py
```

- Local stack only (the target refuses a demo stack); no login is needed, so no seed password.
- Phone numbers, names, user ids and National ID values never leave the database: joins happen inside SQL. The face bucket is "match (distance <= 0.6 / stored score >= 0.4)": `kyc_records.face_match_score` stores `1 - distance` and the limit is a distance (`identity/domain/kyc.py`).
- A REJECTED decision time comes from the `KYC_REJECTED` row of `audit_log` for that record; `n/a` if it is missing.
- A tester who asked for an OTP but never submitted counts in `n` and as neither first-try nor under 3 min.
