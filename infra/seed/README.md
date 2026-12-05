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
- **Idempotent:** rows are upserted by their fixed id (`crew_members` by `(crew_id, user_id)`); a row
  is rewritten only when a manifest field differs, so a second run prints
  `0 inserted, 0 updated` for every table. Columns the manifest does not carry (`is_active`) are
  never reset, so a manager's deactivation survives a restart; a manager's rename of a seeded row
  does not (the manifest wins).
- It never touches tickets and never prints phone numbers.

## Changing the seed
Edit the JSON, keep ids stable (other tasks and tests use them), keep zones non-overlapping
(`backend/packages/civic/tests/test_seed.py` checks validity and overlap), then run `make seed`.
`sample-images/` holds synthetic ID-card images for the e-KYC tests (P0-03); the seed does not use them.
