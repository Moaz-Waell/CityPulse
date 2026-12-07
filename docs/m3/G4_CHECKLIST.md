# Gate G4: Phase 3 clean-clone check (2 laptops)

> **Who:** Moaz (laptop A) and Shahd (laptop B). David's 8 GB laptop is not used for the gate. Both run every step and send the outputs marked 📤 to the architect.
> **Shell:** Git Bash on Windows. No `make`? `make keys` = `bash infra/scripts/gen-keys.sh`, `make smoke` = `bash infra/scripts/smoke.sh`, `make load-qa52 ARGS=…` = `bash tests/load/run-qa52.sh …`.
> **Pass condition (tracker G4):** Phase 3 (P3-01..P3-05, PRs #33–#38) is on `dev`. On a clean clone: civic report with photos → `ACCEPTED` → visible in the app and on the web map; a second report 10 m away → nearby sheet → upvote → `MERGED`; 31 m away → new ticket; QA 5.2 dry run `PASS lost=0 dup_tickets=0`; edge suite green. The availability finding is tracked as P3-06 (not a G4 blocker).
> **Time:** about 40 minutes per laptop. Seed password `CityPulse-dev-2026` (local only).

## 1. Fresh clone, clean volumes, stack up
```bash
cd ~/CityPulse && docker compose down -v --remove-orphans
cd ~ && git clone --branch dev https://github.com/Moaz-Waell/CityPulse.git CityPulse-g4 && cd CityPulse-g4
git log --oneline -1                     # 📤 top commit = the docs/P4-kickoff merge (or #36 if run before it)
make keys && docker compose up -d --build
docker compose ps --format "table {{.Service}}\t{{.Status}}"    # 📤 every service healthy, migrate/seed jobs Exited (0)
SMOKE_STRICT=1 make smoke                # 📤 last line green
```

## 2. Backend suites
```bash
cd backend && uv sync --all-packages --frozen
uv run pytest packages/civic/tests packages/worker/tests -q                 # 📤 summary line
uv run pytest tests/integration -q                                          # 📤 summary line (incl. test_civic_intake, test_civic_dedup_edges)
cd ..
```

## 3. App + console (emulator, `make android-ports`)
1. App as Sara (`01000000009`): report **Roads & Pavement** with 2 photos near Tahrir → receipt **Received** → ticket in **My reports** with both photos. 📤 screenshot.
2. Web console `http://localhost:8080/civic` as Dina (`01000000002`): the ticket's pin and row appear; the drawer shows both photos, no CSP error in DevTools console. 📤 screenshot.
3. A second citizen 10 m away on the same category: either Nour (`01000000011`, only after P3-06 is merged) **or** a citizen you sign up and verify with the demo card (Phase 2 flow). The nearby sheet appears → **Upvote** → **Added as upvote**; Sara's ticket shows `upvote_count` 1 and the second citizen's My reports shows the **Upvoted** chip. 📤 screenshot.
4. A report 31 m away (move the pin) → a **new** ticket (2 tickets on the map). 📤 screenshot.

## 4. QA 5.2 dry run
```bash
make load-qa52 ARGS="--rate 300 --duration 2m --faults 20,40,70,90"   # 📤 the "QA 5.2: PASS — …" line
```

## 5. Release (after both laptops pass; Moaz opens, Shahd approves)
Use the commands from the architect's message (merge commit `dev` → `main`, then tag `m3-phase-3` on the merge commit).
