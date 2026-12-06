# infra/seed — deterministic seed data (P1-02)

`seed_manifest.json` is the **single source** of the fixed demo/test data, so every laptop,
screenshot, test and demo sees the same ids. It holds **no passwords**, and the phone numbers are
`+2010000000NN` placeholders (never real numbers).

| Section | Rows | Loaded by | Into |
|---|---|---|---|
| `departments` | 5 (ids 1–5: ROADS, LIGHTING, WATER, WASTE, PARKS) | `python -m civic.seed` (compose job `seed`) | `citypulse_db.civic.departments` |
| `categories` | 5 (ids 1–5, one per department, `sla_hours` 72/48/24/24/96) | same | `civic.categories` |
| `zones` | 4 axis-aligned rectangles (`bbox` in lng/lat → `geography(Polygon,4326)`) | same | `civic.zones` |
| `crews` | 5 (one per department, spread over the 4 zones) | same | `civic.crews` |
| `crew_members` | 5 (each WORKER user leads one crew; `display_name` = the user's `full_name`) | same | `civic.crew_members` |
| `users` | 10 (1 MANAGER, 2 DISPATCHER, 5 WORKER, 2 CITIZEN: one VERIFIED, one UNVERIFIED) | `identity.cli seed-users` (P1-03, compose job `seed-identity`) | `identity_db.users` |

## How it runs
- `docker compose up` runs `migrate-civic` → `seed` → `civic` (each waits for the previous one to
  exit 0). The job mounts this folder read-only at `/seed` and logs in as the **admin** role, because
  it writes explicit ids into `GENERATED ALWAYS` identity columns (`OVERRIDING SYSTEM VALUE`) and
  then moves each identity sequence to `max(id)`.
- `make seed` re-runs it (`docker compose run --rm seed`).
- **Insert-missing-only** (`ON CONFLICT DO NOTHING`; `crew_members` on its PK `(crew_id, user_id)`):
  the job runs on every `up`, and a manager's runtime edits (QA 5.5, ADR-009) must survive
  restarts, so an existing row is **never rewritten**. A second run prints `(0 inserted)` for every
  table; a deleted seeded row comes back.
- It never touches tickets and never prints phone numbers.

## Changing the seed
Edit the JSON, keep ids stable (other tasks and tests use them), keep zones non-overlapping
(`backend/packages/civic/tests/test_seed.py` checks validity and overlap).
**A manifest change reaches an existing database only after `make reset`** (the volume is
recreated, then `up` migrates and seeds from scratch). `make seed` on an existing database only
adds rows that are missing; it never changes a row that already exists.
`sample-images/` holds synthetic ID-card images for the e-KYC tests (P0-03); the seed does not use them.
