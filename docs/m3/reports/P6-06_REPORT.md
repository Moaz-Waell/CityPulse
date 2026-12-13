# P6-06 — Completion Report

| Field | Value |
|---|---|
| Task | P6-06 — Web console admin: Crews & crew members, Staff accounts, and the public "Set or reset password" page |
| Member | Shahd Osama |
| Agent / model | Claude Code — Opus 5.5 |
| Branch | `feat/P6-06-web-crews-staff` @ `a71de2d` (code) |
| PR | https://github.com/Moaz-Waell/CityPulse/pull/66 |
| Rebased on `origin/dev` at | `c61ceaf` (P6-02, #65): `origin/dev` had no newer commits at the last fetch |
| Overall status | ✅ Complete |

## 1. Summary
- **`/admin/crews`** (R1, R2): a crews table (name, zone, department, Active switch, member count "—" until the members drawer was opened, edit / members actions) with create and edit dialogs. Zone and department are selects, with inactive options labelled. Deactivating asks first: "It can't receive new jobs. Jobs it already has stay with it." A **members drawer** lists members (name, Lead badge, joined date). It has an **"Add worker" combobox** over active WORKER staff that loads every cursor page (100 per page, at most 500) and hides current members. It also has a lead switch (`POST` again with `is_lead`) and remove with a confirm (`DELETE` → `204`). Inactive crews get no "Add worker", and `CREW_INACTIVE` is shown inline.
- **`/admin/staff`** (R3): a staff table (name, phone in mono / tnum / LTR, role badge, Active, created) with role filter chips (All / Worker / Dispatcher / Manager) and cursor **"Load more"** (`limit=50`).
  - **Create dialog:** Arabic-Indic or Persian digits become ASCII. A `201 {user}` answer shows a success panel with the set-password instructions, and `409 PHONE_ALREADY_REGISTERED` appears under the phone field.
  - **Changes:** role select and Active switch (deactivating asks first). Your own row is read-only.
- **`/set-password`** (R5, public, login surface, no language switch, opens in the saved language): a two-step OTP `RESET` flow, with `resend_after` countdown, resend that replaces the `otp_id` and clears the code, and the problem mapping in §6 #1.
- **Login link** (R6): "Set or forgot your password?" under the login form.
- **Privacy (R4):** phone numbers live only in the staff table and staff dialogs. Tests walk the query cache **and** mutation cache, every fetch URL, every toast and a `console.*` spy, using both the exact fixture numbers and an Egyptian-mobile regex.
- **Cache refresh:** every crew write invalidates `queryKeys.civic.crews()`, so triage's assign dialog sees the change. Every staff write invalidates the `queryKeys.identity.staff()` prefix, so the crew picker sees new or changed workers.

## 2. Files created / edited
| Path | Action | What changed |
|---|---|---|
| `frontend/web/src/features/admin-crews/api/{crewsApi,queries}.ts` | created | Crew / member / zone / department / WORKER-staff calls (generated types only); query keys `crews()`, `[...crews(), id, 'members']`, `identity.staff({role:'WORKER', scope:'all'})`; mutations |
| `frontend/web/src/features/admin-crews/model/{patch,workers,validators,problems}.ts` + `model.test.ts` | created | PATCH diff, staff → selectable workers mapper + name filter, name check, problem mapping (`CREW_INACTIVE` added) |
| `frontend/web/src/features/admin-crews/ui/{CrewsTable,CrewDialog,MembersPanel,AddMemberPicker,ConfirmDialog}.tsx` + `CrewsTable.test.tsx` | created | Screens (R1, R2) + 15 screen tests |
| `frontend/web/src/features/admin-crews/ui/{ActiveSwitch,FormBits,messages,useActiveToggle,useCrewProblem}.ts(x)`, `test/{render.tsx,fixtures.ts}`, `index.ts` | created | Copies of the P6-03 patterns (features never import each other); test helpers extended with the R4 leak checker |
| `frontend/web/src/features/admin-staff/**` (`api/{staffApi,queries}.ts`, `model/{digits,validators,problems}.ts` + test, `ui/{StaffTable,StaffDialog,ConfirmDialog,ActiveSwitch,FormBits,messages,useStaffProblem}`, `StaffTable.test.tsx`, `test/*`, `index.ts`) | created | Staff screen (R3) + tests |
| `frontend/web/src/features/set-password/**` (`api/setPasswordApi.ts`, `model/{digits,validators,problems,useCountdown}.ts` + test, `ui/{SetPasswordForm,FormBits,messages}`, `SetPasswordForm.test.tsx`, `test/render.tsx`, `index.ts`) | created | OTP `RESET` flow (R5) + tests |
| `frontend/web/src/pages/admin/{CrewsPage,StaffPage}.tsx` (+ `.test.tsx`), `src/pages/SetPasswordPage.tsx` (+ `.test.tsx`) | created | Page composition |
| `frontend/web/src/pages/admin/adminNav.ts`, `adminRoutes.tsx` | edited | Appended `crews`, `staff` (2 entries + 2 imports) |
| `frontend/web/src/app/router.tsx` | edited | `/set-password` public route next to `/login` (+ its import) |
| `frontend/web/src/features/auth-login/ui/LoginForm.tsx` | edited | One `<Link>` line (+ the `Link` import) |
| `frontend/web/src/shared/i18n/{en,ar}.json` | edited | Appended `admin.nav.crews/staff`, `admin.crews.*`, `admin.staff.*`, `setPassword.*` (text insertion; nothing reordered or reformatted) |
| `docs/m3/reports/P6-06_REPORT.md`, `docs/m3/reports/assets/P6-06-*.png` | created | This report + 20 screenshots |

### Out-of-scope edits (files not listed in the Task Prompt)
| Path | Why it was necessary |
|---|---|
| `frontend/web/src/app/router.test.tsx` | Approved before coding. R8 asks for router tests (`/admin/crews` MANAGER only, `/set-password` reachable signed out). Pages may not import `app` (eslint boundaries), so I appended one `describe` block (7 tests). |
| `frontend/web/src/pages/admin/AdminLayout.test.tsx` | P6-03's tests asserted the exact 3-item nav (`['departments','categories','zones']`), so appending `crews` / `staff` broke them. I extended both expected lists by the two new entries (3 lines). |

`queryKeys.identity.staff()` already existed, so `src/shared/api/queryKeys.ts` is untouched.

## 3. Acceptance Criteria check
| AC | Status | Evidence |
|---|---|---|
| AC1 | ✅ | `npm run lint && npm run typecheck && npm test -- --run && npm run build` green (§4). Only the generated types are used (`StaffMemberView`, `StaffUserResponse`, `CrewOut`, `CrewMemberOut`, `OtpRequestResponse`, `PasswordResetRequest` …). R8 test list in §10. |
| AC2 | ✅ | Live, after `make reset`: Mona created **Test Worker** (WORKER, spare `+201000000150`, typed in Arabic-Indic digits) → success panel → `/set-password` → console SMS code from `docker compose logs worker` (not reproduced here) → a wrong code first showed `OTP_INVALID` under the code field → the real code gave "Password set" → the emulator app (`citypulse_pixel`) signed in as that worker and showed **"No work orders right now"**. Screenshots: `P6-06-staff-create.png`, `P6-06-staff-created.png`, `P6-06-set-password-step1.png`, `P6-06-set-password-wrong-code.png`, `P6-06-set-password-done.png`, `P6-06-app-no-work-orders.png` |
| AC3 | ✅ | Mona added Test Worker to **Downtown Roads Crew** (crew 1) with the keyboard combobox (member count → 2), toggled lead on and off, filed a demo report as Sara (CP-F97405E8, Downtown), assigned it to crew 1 on `/triage` → the worker's app listed it after pull-to-refresh. Mona removed him (confirm) → after refresh his list was empty again. Screenshots: `P6-06-crew-members.png`, `P6-06-app-work-order.png`, `P6-06-member-remove-confirm.png`, `P6-06-app-after-remove.png` |
| AC4 | ✅ | Created **Zamalek Roads Crew** (Zamalek, Roads) → it appeared in the triage (re)assign dialog under "Same department". Deactivated it with the confirm text → the dialog showed it in the **"Inactive"** group, radio disabled. Screenshots: `P6-06-crew-create.png`, `P6-06-assign-new-crew.png`, `P6-06-crew-deactivate-confirm.png`, `P6-06-assign-inactive-crew.png` |
| AC5 | ✅ | Screenshots in `docs/m3/reports/assets/P6-06-*`: crews + members (`P6-06-crew-members-wrap.png`), staff (`P6-06-staff.png`, `P6-06-staff-409.png`), set-password steps, Arabic: `P6-06-crews-ar.png`, `P6-06-crew-members-ar.png`, `P6-06-set-password-ar.png`. Demo data only. The only phone numbers shown are the seeded `+2010000000NN` accounts and the spare `+201000000150`. |
| AC6 | ✅ | PR #66 checks: `web` ✅ · `agent-docs` ✅ · `protected-docs` ✅ · `no-ai-attribution` ✅ (§4); report written |

## 4. Verification commands — real results
```text
cd frontend/web
npm ci                      → added packages, "found 0 vulnerabilities"
npm run gen:api             → wrote openapi-{civic,emergency,identity}.ts; git status: no change
npm run lint                → eslint . --max-warnings 0   (no output = 0 problems)
npm run typecheck           → tsc -b --noEmit             (no errors)
npm test -- --run           → Test Files 68 passed (68) · Tests 921 passed (921)
npm run build               → ✓ built in 2.60s (the existing ">500 kB chunk" warning only)

repo root:
printf 'reset\n' | make reset → down -v, up -d --build, migrations + seeds exited 0, "reset done"
make smoke                    → gateway /healthz 200; identity/civic/emergency openapi 200; jwks 200;
                                web console 200; /api/nope 404; worker started (4 consumers); "smoke: done"
make android-ports            → tcp:8080, tcp:9000 reversed (after booting the citypulse_pixel AVD)
npm run dev                   → http://localhost:5173 (live checks in §3)
OTP: docker compose logs worker --since 3m | grep "OTP for"  → one line, code used, not recorded
```
P6-06 tests in the counts above: admin-crews 23 (model 8 + screen 15), admin-staff 15 (5 + 10), set-password 13 (5 + 8), pages 4, router 7.

**PR CI** (PR #66, run on `98c28c1`, `gh pr checks 66`):
```text
web               pass  1m36s
agent-docs        pass  7s
no-ai-attribution pass  6s
protected-docs    pass  12s
Graphify          skipping (external app, not a repo check)
```

### 4b. Live verification by proxy
Not needed: Shahd's laptop (32 GB) ran the stack, the emulator and the console together (§3 AC2–AC5).

## 5. Problems faced & how they were fixed
R8 test list (AC1): see §10.

| # | Problem | Root cause | Fix |
|---|---|---|---|
| 1 | `npx prettier --write` reformatted my new files to double quotes + semicolons | The web package has no prettier; `npx` fetched one with its defaults | Reformatted only my new files with the closest repo style (single quotes, no semicolons, width 130). Lint, typecheck and tests reran green. No tracked file outside my list was touched. |
| 2 | Lint: `jsx-a11y/click-events-have-key-events` on the picker's `role="option"` items | Options take clicks, while the keyboard is handled by the combobox input (`aria-activedescendant`) | Added an Enter/Space `onKeyDown` on each option (no rule disabled) |
| 3 | P6-03's `AdminLayout.test.tsx` failed (expected 3 nav items, got 5) | Exact-list assertions | Extended both lists (out-of-scope edit, §2) |
| 4 | A test expected 2 member-list GETs after a `404` on remove and got 3 | The 404 reloads members **and** crews, and the crews prefix also covers the member key | Assert `≥ 2` (both reloads are intended) |
| 5 | Live: long member names were truncated next to the Lead badge in the 400 px drawer ("Omar Roads W…") | `truncate` on the name | The name row wraps (`flex-wrap`, `break-words`). Commit `a71de2d`, screenshot `P6-06-crew-members-wrap.png` |
| 6 | Live: `make android-ports` waited forever | No emulator was running (`adb reverse` waits for a device) | Booted the `citypulse_pixel` AVD, waited for `sys.boot_completed`, re-ran it |
| 7 | `npm ci` after the live run failed with `EPERM` | The Vite dev server's node process outlived its stopped shell (same as P6-02 §5 #8) | Found the PID listening on :5173 (node.exe), stopped that one process and re-ran `npm ci`. All green. |
| 8 | After `make reset` the triage queue was empty, so AC3 had nothing to assign | Reset clears tickets | Filed one demo report through the public API as the seeded citizen Sara (presigned `PUT` of `tests/load/fixtures/report.jpg`, then `POST /tickets` with an `Idempotency-Key`). The script was a throwaway in the scratchpad, not committed. |

## 6. Unresolved issues / known limitations
| # | Issue | Impact | Suggested next step |
|---|---|---|---|
| 1 | **Approved deviation from R5:** `429 OTP_ATTEMPTS_EXCEEDED` on `/auth/password-reset` returns to step 1 with "Too many wrong codes. Request a new code." instead of a countdown. A countdown followed by the same code can never succeed. `429 OTP_LIMIT` and `503` keep the §18 wait (button "Wait N s"). | None for users; it differs from R5's wording | Record in architecture §21.3 (see §9) |
| 2 | Task §1 says the login feature already turns Arabic-Indic digits into ASCII, but there is no such code on the web. The login form sends the phone as typed. | Staff who type Arabic-Indic digits on `/login` get "Wrong phone number or password" (checked live: `POST /auth/login` with Arabic-Indic digits → `401 INVALID_CREDENTIALS`) | R6 allowed only one line in login, so I didn't change it. `admin-staff` and `set-password` each have their own `model/digits.ts`. Follow-up: add `toAsciiDigits` to login (or a shared helper in `shared/lib`). |
| 3 | `LoginForm.tsx` and `router.tsx` each changed 2 lines (the link/route line + its import), not exactly one | None | — |
| 4 | Members drawer: the member count in the table appears only for crews whose drawer was opened, as R1 specifies. There is no bulk member-count route. | By design | — |
| 5 | A member's `display_name` is a copy of the staff `full_name` at add time. Renaming a staff account is out of scope (no route), so names can't drift today. | None in M3 | — |

## 7. Manual human steps needed
- None. Reviewer: the live check needs the stack, `make android-ports` with the emulator, and `npm run dev`. Get the OTP code from `docker compose logs worker --since 2m | grep "OTP for"` (local only).

## 8. Contract & architecture checks
- [x] Endpoints / fields / codes as in SAD Table 4.3/4.4 + architecture §15, §16, §20.3, §21.1, §21.3. No invented field. `POST/PATCH /staff` unwrap `{user}` per the generated `StaffUserResponse`.
- [x] eslint boundaries pass. No feature imports another feature; pages reach features through `index.ts`.
- [x] No secrets or PII in code, logs, fixtures or commits. Fixture phones are spare `+2010000001xx` / `+2010000002xx` test numbers. The OTP code is not recorded anywhere. R4 is tested for keys, URLs, toasts and console. In the live browser console log, a regex for Egyptian mobiles found **0** matches.
- [x] OpenAPI unchanged (web-only task; `gen:api` produced no diff)
- [x] Design System tokens only: token spacing steps, `w-full`, `max-w-dialog`, existing colour tokens. No `h-96`-style sizes and no arbitrary values (guard test green). Logical CSS (`ps-10`, `start-3`, `ms-1`, `text-start/end`), RTL checked live.
- [x] No AI attribution in any commit or the PR text
- [x] Commits authored by `shahd-soud`

## 9. Proposed design changes (for the architect → ADR)
| Proposal | Reason | Affected docs |
|---|---|---|
| Record the `/set-password` problem mapping: `410` and `429 OTP_ATTEMPTS_EXCEEDED` → back to step 1; `429 OTP_LIMIT` / `503` → §18 wait; `422 OTP_INVALID` → under the code (server's neutral text); `422` field `new_password` → under the password; resend replaces `otp_id` and clears the code | §6 #1 (approved deviation) | architecture.md §21.3 |
| Record that the console's own staff row is read-only (role and Active), matching identity's `422` for self role change or self deactivation | UI rule not written anywhere | architecture.md §21.3 |
| Add Arabic-Indic digit normalisation to the console login form, ideally with a shared `shared/lib/digits.ts` (three features need it now) | §6 #2 | CLAUDE.md §7.1 / a P7 polish task |

## 10. Notes for the next task / reviewer
**R8 tests (Vitest):**
- **Mappers / model**
  - `admin-crews/model/model.test.ts`: `crewPatch` diff, `selectableWorkers` (active WORKER minus members, sorted, no phone), name filter, `describeCrewProblem` (`CREW_INACTIVE`, `404`, `503`).
  - `admin-staff/model/model.test.ts`: Arabic-Indic and Persian → ASCII, phone clean-up, validators, `409 PHONE_ALREADY_REGISTERED` → `phone_number`.
  - `set-password/model/model.test.ts`: validators (digits, policy, confirm), `describeResetProblem` (410 / 429 kinds / 503 / `OTP_INVALID` / weak password).
- **Crews screen** (`CrewsTable.test.tsx`)
  - List: inactive labelled, "—" count.
  - Create: required fields, `POST` body, toast, reload.
  - Edit: Save disabled until a change, PATCH diff, `422` field error, `404` close + reload + toast.
  - Deactivate: confirm text, `PATCH {is_active:false}`, `503` "Wait 5 s".
  - Members: list, Lead badge, count fills in; add with the keyboard across 2 cursor pages, with members and inactive staff hidden; lead toggle body; remove confirm → `DELETE` 204; remove `404`.
  - Inactive crew: no picker and no staff fetch; `CREW_INACTIVE` shown inline with the choice kept.
  - R4 leak check.
- **Staff screen** (`StaffTable.test.tsx`)
  - List: mono, LTR phone, badge, "Load more" cursor; role chips → `?role=`.
  - Create: Arabic-Indic → `01000000199`, success panel; client checks; `409` under the phone field, cleared on edit.
  - Changes: role change `PATCH {role}`; deactivate confirm; own role and Active disabled.
  - Cache: a write invalidates the picker key `identity.staff({role:'WORKER',scope:'all'})`.
  - R4 leak check (with a `503` toast).
- **Set-password** (`SetPasswordForm.test.tsx`)
  - Success: `202` → `204` (ASCII phone and code, `otp_id` kept, no `Authorization` header, sign-in link); client checks.
  - Errors: weak-password `422` and `OTP_INVALID` inline; `410` → step 1; `429 OTP_ATTEMPTS_EXCEEDED` → step 1; `429 OTP_LIMIT` "Wait 4 s → 3 s → Send code".
  - Resend: after `resend_after`, replaces `otp_id` and clears the code.
  - R4 leak check.
- **Pages:** `CrewsPage` / `StaffPage` compose; `SetPasswordPage` login surface + opens in Arabic RTL from the saved language.
- **Router** (`router.test.tsx`, P6-06 block): `/admin/crews` and `/admin/staff` for MANAGER with the tab marked; DISPATCHER / WORKER / CITIZEN turned away from `/admin/crews`; signed out `/admin/staff` → `/login`; login link → `/set-password` reachable signed out, with no language switch.

**Patterns to reuse:**
- `test/render.tsx` in each P6-06 feature exports `expectNoPhoneLeak(client, fetchMock, toasts, consoleLines, phones)`, `recordToasts()` and `spyConsole()`. Copy them for any screen that shows staff data.
- The worker picker key is `queryKeys.identity.staff({ role: 'WORKER', scope: 'all' })`. Staff writes invalidate the whole `identity.staff()` prefix.
- Member list key: `[...queryKeys.civic.crews(), crewId, 'members']`. A crew write refreshes it too, because it sits under the prefix.

**Live data left after the check:** staff "Test Worker" (`+201000000150`, password set, no crew), crew "Zamalek Roads Crew" (inactive), ticket CP-F97405E8 (ASSIGNED to Downtown Roads Crew). `make reset` clears them.
