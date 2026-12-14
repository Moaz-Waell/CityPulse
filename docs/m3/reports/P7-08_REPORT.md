# P7-08 — Completion Report

| Field | Value |
|---|---|
| Task | P7-08 — Demo-stack safety: private seed password guard and a safe QA 5.3 test number |
| Member | Moaz Wael |
| Agent / model | Claude Code — Claude Opus 5.5 |
| Branch | `fix/P7-08-demo-safety` @ `61cda50` (only report commits follow) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/76 |
| Up to date with `origin/dev` at | `d5de037` |
| Overall status | ✅ Complete. Open points in §6, none blocks the merge |

## 1. Summary
- **`make demo` and `make tunnel` refuse an empty or public default `SEED_USER_PASSWORD`**: one line, exit 2, no password printed, nothing started.
- **Three layers behind that:** Compose stops on an empty value; the seed job runs with `APP_ENV=demo` and refuses the default (exit 2); `identity` on the demo stack starts only after the seed job succeeded.
- **The six live-stack test targets refuse the demo stack** in about 2 s and send nothing.
- **QA 5.3 uses a spare test number** (range `+2010000001xx`). `make security`: 15 passed, 0 known gaps.
- **A private password in `.env` no longer breaks the test targets on a local stack:** the Makefile passes them the value Compose uses, as an environment variable.
- **Not tested live: `make tunnel`.** Only its refusal was run. No tunnel was opened in this task.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `compose.demo.yaml` | edited | R1: `seed-identity` gets `APP_ENV: demo` and a required password; `identity` waits for it |
| `backend/packages/identity/src/identity/cli.py` | edited | R1: the existing refusal exits 2 instead of 1 |
| `backend/packages/identity/tests/test_cli_seed_users.py` | created | R1: 3 cases (demo + empty, demo + default, local default then demo private) |
| `infra/scripts/require-local-stack.sh` | created | R2 guard |
| `Makefile` | edited | R1 pre-check, R2 prerequisite on six targets, seed password passed at recipe time |
| `tests/security/qa53_live.py` | edited | R3 number, its comment, and the matching sample log line |
| `docs/m3/qa/qa53/**` | regenerated | One failed and one passed run (§5 #3) |
| `docs/m3/DEMO_RUNBOOK.md` | edited | R4; also removed an empty line that split the `.env` table |
| `docs/m3/reports/P7-08_REPORT.md` | created | This report |

### Out-of-scope edits (approved by Moaz before coding)
| Path | Why it was necessary |
|---|---|
| `backend/packages/identity/tests/test_cli_seed.py` | One test expected exit 1 |
| `compose.yaml` | One comment said "exit 1" |

`seed-users` already had the check. It never fired because `seed-identity` was missing from `compose.demo.yaml` and ran with `APP_ENV=local`. The fix is the environment; the code change is only the exit code.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | §4: 2200 passed, 1 skipped; ruff, mypy, 9 contracts |
| AC2 | ✅ | §4b rows 1–5 |
| AC3 | ✅ | §4b rows 6–9 |
| AC4 | ✅ | §4: fresh local stack, `smoke: done`, 15 passed and 0 known gaps, contract 606 passed |
| AC5 | ✅ | `CLEAN` |
| AC6 | ✅ | §4 |

## 4. Verification commands — real results
```text
$ cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy packages && uv run lint-imports
All checks passed! · 380 files already formatted · no issues found in 345 source files · 9 kept, 0 broken
$ uv run pytest packages -q
2200 passed, 1 skipped in 311.39s

$ printf 'reset\n' | make reset && make smoke && make security && make contract      (local stack)
reset exit=0 · smoke: done
security: 15 passed in 48.37s, 0 known gaps, app_env=local, console_sms_lines=1
contract: 606 passed, 1 skipped

$ make e2e                                  (local stack seeded with the private password from .env)
4 passed in 61.97s      (its evidence files were restored: not part of this task)

$ make down && printf 'reset\n' | make resilience        (nothing running, evidence outside the repo)
F1, F2, F3, F4 passed · resilience: all passed · exit 0

$ SEED_USER_PASSWORD=<dummy value> make -n security | grep -c <dummy value>
0      (also 0 for e2e, demo, resilience, load-qa51, load-qa52, probe-analytics)
$ make -n security
sh infra/scripts/require-local-stack.sh
SEED_USER_PASSWORD="$(docker compose config --environment </dev/null 2>/dev/null | sed -n 's/^SEED_USER_PASSWORD=//p' | tr -d '\r')"; export SEED_USER_PASSWORD; cd backend && … pytest … qa53_live.py -q -m live

$ grep -rnE '<AC5 pattern>' docs/m3/qa/qa53 docs/m3/DEMO_RUNBOOK.md docs/m3/reports/P7-08_REPORT.md || echo CLEAN
CLEAN
```

**PR CI:** on `61cda50` (all code commits): `backend` ✅ (5 min 34 s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. `web`, `mobile` and `tokens` did not run (no files of theirs changed). The outside app Graphify was skipped. Again on `97a3a2f` (report commits only): `backend` ✅ (5 min 36 s) · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅. The last push adds only this line.

### 4b. Live checks on the demo stack (15 December 2026, Moaz's laptop)
All local data was deleted first (`docker compose down -v`), so no old SMS job could be sent.

| # | Step | Result | Evidence |
|---|---|---|---|
| 1 | `make demo`, default password | ✅ refused, exit 2 | `refused: set a private SEED_USER_PASSWORD in .env - see DEMO_RUNBOOK.md section 5` |
| 2 | `make demo`, empty password; `make tunnel`, empty and default | ✅ refused, exit 2 | Same line |
| 3 | Demo compose files without `make`, default password (separate project, no worker) | ✅ `identity` does not start | `seed-identity` exited 2, `identity` stayed `created` |
| 4 | `make demo`, private password | ✅ healthy | `make smoke` → `smoke: done`; `seed-identity` exited 0 |
| 5 | Mona signs in with the public default password | ✅ refused | `401 INVALID_CREDENTIALS` |
| 6 | Six test targets, demo stack up | ✅ each exit 2 | `security` 2.1 s, `e2e` 2.2 s, `probe-analytics` 2.1 s, `load-qa52` 2.1 s, `resilience` 2.1 s, `load-qa51 ARGS="--mode normal"` 2.1 s |
| 7 | Message | ✅ | `refused: test targets run on a local stack only; the running worker has SMS_PROVIDER=android_gateway APP_ENV=demo (see DEMO_RUNBOOK.md section 5)` |
| 8 | Nothing was sent | ✅ | Before and after: users 11, OTP rows 0, `notify.outbound` 0, `sms sent` log lines 0 |
| 9 | SMS Gateway app | ✅ nothing new: the newest message is still 14 Dec 2026, 7:24:42 PM, 3 messages in total | Checked by Moaz |

Guard without a running worker:

| Case | Result |
|---|---|
| Demo stack up, worker stopped | ✅ refused, exit 2 |
| Local stack up, worker stopped | ✅ refused, exit 2: `refused: the stack is up but its worker is not running; on a local stack run 'make up' first (…)` |
| Nothing running | ✅ allowed |

## 5. Problems faced & how they were fixed
| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | A refused seed job would not have stopped the rest of the demo stack | Nothing depended on `seed-identity` | `identity` waits for it in `compose.demo.yaml` |
| 2 | With a local stack running, `printf 'reset\n' \| make resilience` would have aborted | The guard's `docker compose exec` read the piped answer | The guard and the password lookup read from `/dev/null`; tested with a piped answer |
| 3 | First `make security` run: 8 passed, 7 errors | `.env` has the laptop's LAN address in `STORAGE_PUBLIC_ENDPOINT` for the demo; the test client expects `localhost:9000` | Second fresh stack with `STORAGE_PUBLIC_ENDPOINT=http://localhost:9000` set in the shell: 15/15. Both raw files are kept |
| 4 | `make e2e` writes evidence on every run | By design | Its files were restored |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | `make tunnel` was not tested live with a private password | The refusal is proven; the start with the new `depends_on` is not | Run it once at T-24 h |
| 2 | Scripts started without `make` (`bash tests/load/run-qa51.sh`, `pytest`) have no guard | They could reach a demo stack | Runbook says so; §9 |
| 3 | The guard checks the worker only. During the runbook's OTP fallback the worker runs as `local`/`console` while the rest is the demo stack, so the targets are allowed | No SMS, but test data in the demo stack | Switch the worker back before anything else |
| 4 | **The first `make security` run failed (8 passed, 7 errors)** because `.env` had `STORAGE_PUBLIC_ENDPOINT` set to the LAN address for the demo. Both runs are in `docs/m3/qa/qa53/`: `qa53-20261214T223508Z.json` (failed), `qa53-20261214T223629Z.json` (15 passed) | Every test target that uploads or opens a photo fails in the same way after a demo | Runbook section 5 says to switch it back; §9 |
| 5 | A `$` in the password is expanded by Compose, which may print a part of it in a warning | Wrong or partly visible password | Runbook forbids `$` |
| 6 | The SMS Gateway app shows a message of 2 December 2026, 12:31 AM, older than this task. Dec 2 recipient not checked | One OTP text, no account access | None; the guards of this task prevent a repeat through the test targets |

## 7. Manual human steps needed
- [ ] Shahd: review and merge.
- [ ] Shahd: put the same private `SEED_USER_PASSWORD` in `.env` on the backup laptop (from the offline secrets file).

## 8. Contract & architecture checks
- [x] Endpoints / fields / error codes: no change
- [x] `uv run lint-imports` passes (9 kept)
- [x] No secrets or PII in code, logs, fixtures, or commits
- [x] OpenAPI: no route changed
- [x] Design System: no UI work
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by the member's own git identity

### Who reads `SEED_USER_PASSWORD`
| Reader | From | Works with a private value? |
|---|---|---|
| `seed-identity` job, `identity.cli` | Compose (shell, then `.env`) | Yes |
| `make smoke` | Does not sign in | Yes |
| `backend/tests/e2e/client.py` (used by `e2e`, `security`, `qa51_console.py`, `analytics_probe.py`, `resilience/checks.py`) | Shell only, else the public default | Yes, through `make` |
| `qa-5-1-sos.js`, `qa-5-2-civic-spike.js` (k6), `run-qa51.sh` | Shell only, else the public default | Yes, through `make` |
| `backend/scripts/simulate_sos.py` | Shell only, else the public default | Only if the variable is set by hand |
| Playwright config (P7-04) | Not on `dev` and no branch pushed yet | Not checked, see §9 |

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| **The test number is not the protection; the guard is.** Every `+2010…` number has the format of a real mobile number, so the spare one could belong to somebody | The documented placeholder ranges cannot be proven unassigned. The old number was also inside the manifest's range | `infra/seed/README.md` |
| P7-04: check that the Playwright config reads `SEED_USER_PASSWORD` from the shell, and give `e2e-web` the `require-local-stack` prerequisite and `$(WITH_SEED_PASSWORD)` | Not visible from this branch | `Makefile`, `frontend/web` |
| The test targets force `STORAGE_PUBLIC_ENDPOINT=http://localhost:9000` for their own runs, or the runbook line added here ("set it back after the demo") stays the rule. Forcing it in the target alone is not enough: the running services sign the URLs, so the stack must start with it too | §6 #4 | `Makefile`, `DEMO_RUNBOOK.md` |
| **Open issue: leftover load-test users.** `load-citizens` users keep the public default password and survive `make demo` on reused data, so anyone on the network could sign in as one of them (citizen role). The push security review of this PR reported it too (MEDIUM, "Default credentials / incomplete security gate", `compose.demo.yaml`). Proposed fix (M4 debt or a later task): `make demo` refuses when load users exist, or `load-citizens` uses a random password | The new checks cover the seeded accounts only. The mitigation today is the runbook's wipe step: `docker compose down -v` before `make demo` | `identity.cli`, `Makefile`, `tests/load`, architecture §22.3 |
| Call `require-local-stack.sh` inside the load and resilience scripts too | §6 #2 | `tests/load`, `tests/resilience` |
| `CLAUDE.md` §8 and §9: the six targets refuse the demo stack; `make demo` needs a private seed password | New rules | `CLAUDE.md`, ADR-013 |

## 10. Notes for the next task / reviewer
- A new target that signs in on a live stack needs both parts: the `require-local-stack` prerequisite and `@$(WITH_SEED_PASSWORD)`. Keep the `@`.
- On the demo stack, a password that breaks the policy now keeps `identity` down. `make logs s=seed-identity` shows why.
